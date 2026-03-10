/**
 * Comprehensive tests for the Analysis page.
 *
 * Covers: basic renders, auth redirect, stock selection, tab switching,
 * fundamental / technical / sentiment / committee tabs, error state,
 * watchlist toggle, WACC config, refresh, WebSocket states, REST fallback,
 * overview tab, price chart rendering, and live technical indicators.
 */
import { render, screen, fireEvent, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ChartModeProvider } from "@/contexts/ChartModeContext";

// ─── localStorage mock ────────────────────────────────────────────
const localStorageMock = (() => {
  let store: Record<string, string> = {};
  return {
    getItem: jest.fn((key: string) => store[key] ?? null),
    setItem: jest.fn((key: string, value: string) => { store[key] = value; }),
    removeItem: jest.fn((key: string) => { delete store[key]; }),
    clear: jest.fn(() => { store = {}; }),
    get _store() { return store; },
  };
})();
Object.defineProperty(window, "localStorage", { value: localStorageMock });

// ─── Phosphor icons ───────────────────────────────────────────────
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

// ─── next/navigation ──────────────────────────────────────────────
const mockPush = jest.fn();
const mockReplace = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockReplace, back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/analysis",
  useSearchParams: () => new URLSearchParams(),
}));

// ─── i18n ─────────────────────────────────────────────────────────
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "analysis.title": "Analysis",
      };
      return map[key] || key;
    },
  }),
}));

// ─── sonner ───────────────────────────────────────────────────────
const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

// ─── API & auth store ─────────────────────────────────────────────
const defaultAuthState = {
  user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
  token: "tok",
  isAuthenticated: true,
  _hasHydrated: true,
};

let mockAuthState = { ...defaultAuthState };

const mockDeep = jest.fn().mockResolvedValue({
  action: "BUY",
  overall_confidence: 75.0,
  analysis: { fundamental: {}, technical: {}, sentiment: {} },
});
const mockCommittee = jest.fn().mockResolvedValue({});
const mockHistory = jest.fn().mockResolvedValue({ data: [] });
const mockQuote = jest.fn().mockResolvedValue({ price: 150, change: 2.5, change_percent: 1.7 });

jest.mock("@/lib/api", () => ({
  analysisApi: {
    deep: (...args: unknown[]) => mockDeep(...args),
    fundamental: jest.fn().mockResolvedValue({}),
    committee: (...args: unknown[]) => mockCommittee(...args),
  },
  marketApi: {
    history: (...args: unknown[]) => mockHistory(...args),
    quote: (...args: unknown[]) => mockQuote(...args),
  },
  useAuthStore: jest.fn((selector?: (s: typeof defaultAuthState) => unknown) => {
    return selector ? selector(mockAuthState) : mockAuthState;
  }),
}));

// ─── lib/utils ────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

// ─── Mock child components ────────────────────────────────────────
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-layout">{children}</div>
  ),
}));

let capturedOnSelect: ((symbol: string) => void) | null = null;
jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: (props: { onSelect: (s: string) => void; label?: string; selectedSymbol?: string | null }) => {
    capturedOnSelect = props.onSelect;
    return (
      <div data-testid="ticker-search" data-selected={props.selectedSymbol ?? ""}>
        {props.label}
        <button data-testid="select-aapl" onClick={() => props.onSelect("AAPL")}>
          Select AAPL
        </button>
        <button data-testid="select-msft" onClick={() => props.onSelect("MSFT")}>
          Select MSFT
        </button>
      </div>
    );
  },
}));

let capturedWaccOnChange: ((config: unknown) => void) | null = null;
jest.mock("@/components/WACCSettings", () => ({
  WACCSettings: (props: { onChange?: (config: unknown) => void }) => {
    capturedWaccOnChange = props.onChange ?? null;
    return <div data-testid="wacc-settings" />;
  },
}));

jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

// ─── Streaming hook ───────────────────────────────────────────────
const mockStartStream = jest.fn();
const mockAbortStream = jest.fn();
const mockResetStream = jest.fn();
let streamingState = { content: "", status: "idle" as string, error: null as string | null };

jest.mock("@/hooks/useStreaming", () => ({
  useStreaming: () => ({
    streamedText: streamingState.content,
    content: streamingState.content,
    status: streamingState.status,
    error: streamingState.error,
    isStreaming: streamingState.status === "streaming",
    start: mockStartStream,
    startStream: mockStartStream,
    abort: mockAbortStream,
    reset: mockResetStream,
  }),
}));

// ─── WebSocket analysis hook ──────────────────────────────────────
const mockAnalyze = jest.fn();
const mockCancel = jest.fn();
const mockUnsubscribeTechnical = jest.fn();

interface WSMockState {
  status: string;
  result: Record<string, unknown> | null;
  error: string | null;
  progress: number;
  phases: Array<{ phase: string; progress: number; message: string; partial_data?: Record<string, unknown> | null }>;
  currentPhase: string | null;
  technicalData: Record<string, unknown> | null;
}

let wsMockState: WSMockState = {
  status: "idle",
  result: null,
  error: null,
  progress: 0,
  phases: [],
  currentPhase: null,
  technicalData: null,
};

let capturedOnComplete: ((result: Record<string, unknown>) => void) | null = null;
let capturedOnError: ((err: string) => void) | null = null;

jest.mock("@/hooks/useDeepAnalysisWS", () => ({
  useDeepAnalysisWS: (opts?: { onComplete?: (r: Record<string, unknown>) => void; onError?: (e: string) => void }) => {
    capturedOnComplete = opts?.onComplete ?? null;
    capturedOnError = opts?.onError ?? null;
    return {
      status: wsMockState.status,
      result: wsMockState.result,
      error: wsMockState.error,
      progress: wsMockState.progress,
      phases: wsMockState.phases,
      currentPhase: wsMockState.currentPhase,
      technicalData: wsMockState.technicalData,
      analyze: mockAnalyze,
      cancel: mockCancel,
      abort: mockCancel,
      subscribeTechnical: jest.fn(),
      unsubscribeTechnical: mockUnsubscribeTechnical,
    };
  },
}));

/* ── next/dynamic ── */
jest.mock("next/dynamic", () => {
  return (loader: () => Promise<any>, opts?: any) => {
    const DynamicMock = (props: any) => <div data-testid="dynamic-component" />;
    DynamicMock.displayName = "DynamicMock";
    return DynamicMock;
  };
});

/* ── Chart components ── */
jest.mock("@/components/charts/ChartWrapper", () => ({
  ChartWrapper: (props: any) => (
    <div data-testid="chart-wrapper" data-ticker={props.ticker}>
      <button>1M</button>
      <button>3M</button>
      <button>6M</button>
      <button>1Y</button>
    </div>
  ),
}));

// ─── Import after mocks ──────────────────────────────────────────
import AnalysisPage from "../page";

// ─── Helpers ──────────────────────────────────────────────────────
function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><ChartModeProvider>{ui}</ChartModeProvider></QueryClientProvider>);
}

function resetAllMockState() {
  mockAuthState = { ...defaultAuthState };
  wsMockState = {
    status: "idle",
    result: null,
    error: null,
    progress: 0,
    phases: [],
    currentPhase: null,
    technicalData: null,
  };
  streamingState = { content: "", status: "idle", error: null };
  localStorageMock.clear();
  capturedOnSelect = null;
  capturedOnComplete = null;
  capturedOnError = null;
  capturedWaccOnChange = null;
}

// Full analysis result fixture
const fullAnalysisResult = {
  symbol: "AAPL",
  timestamp: "2026-02-16T12:00:00Z",
  action: "BUY",
  target_price: 210.0,
  stop_loss_price: 170.0,
  overall_score: 0.65,
  overall_confidence: 82.5,
  from_cache: false,
  analysis_duration_ms: 3400,
  disclaimer: "This is not financial advice.",
  analysis: {
    fundamental: {
      verdict: "BUY",
      confidence: 85.0,
      upside_potential: 0.25,
      current_price: 185.0,
      dcf_value: 220.0,
      ddm_value: 200.0,
      comparable_value: 210.0,
      intrinsic_value: 215.0,
      ratios: { pe_ratio: 28.5, pb_ratio: 12.1, roe: 0.35, debt_to_equity: 1.2 },
      summary: "Apple shows strong fundamentals with solid revenue growth.",
    },
    technical: {
      signal: "buy",
      signal_label: "Bullish",
      confidence: 78.0,
      trend_strength: 0.72,
      indicators: { rsi: 55, macd: 1.23, sma_20: 182.0 },
      support_levels: [175.0, 168.0],
      resistance_levels: [195.0, 205.0],
      patterns: ["Golden Cross", "Ascending Triangle"],
      summary: "Bullish technical setup with strong momentum.",
    },
    sentiment: {
      overall_sentiment: "POSITIVE",
      sentiment_score: 0.72,
      news_sentiment: 0.65,
      social_sentiment: 0.8,
      key_topics: ["iPhone Sales", "AI Integration", "Services Revenue"],
      recent_headlines: [
        { title: "Apple Reports Record Revenue", source: "Reuters" },
        { title: "New AI Features Coming to iPhone", source: "Bloomberg" },
        "Apple stock rises on earnings beat",
      ],
      summary: "Overall positive sentiment driven by strong earnings.",
    },
  },
};

// ═════════════════════════════════════════════════════════════════
// TEST SUITES
// ═════════════════════════════════════════════════════════════════

describe("AnalysisPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    resetAllMockState();
  });

  // ─── 1. Basic renders ──────────────────────────────────────────
  describe("basic renders", () => {
    it("renders without crashing", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
    });

    it("displays the page heading", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Deep Stock Analysis")).toBeInTheDocument();
    });

    it("renders the ticker search component", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByTestId("ticker-search")).toBeInTheDocument();
    });

    it("does not render WACC settings on initial page (now inside Fundamental tab)", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByTestId("wacc-settings")).not.toBeInTheDocument();
    });

    it("shows subtitle text", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText(/AI-powered fundamental, technical & sentiment analysis/)).toBeInTheDocument();
    });

    it("shows empty state when no symbol is selected", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Search for a Stock")).toBeInTheDocument();
      expect(screen.getByText(/Enter a stock ticker/)).toBeInTheDocument();
    });

    it("displays feature cards in empty state", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Fundamental")).toBeInTheDocument();
      expect(screen.getByText("Technical")).toBeInTheDocument();
      expect(screen.getByText("Sentiment")).toBeInTheDocument();
      expect(screen.getByText("DCF, DDM, ratios")).toBeInTheDocument();
      expect(screen.getByText("RSI, MACD, trends")).toBeInTheDocument();
      expect(screen.getByText("News, social media")).toBeInTheDocument();
    });

    it("shows back-to-dashboard button", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByLabelText("Back to dashboard")).toBeInTheDocument();
    });

    it("navigates to dashboard when back button clicked", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByLabelText("Back to dashboard"));
      expect(mockPush).toHaveBeenCalledWith("/dashboard");
    });
  });

  // ─── 2. Loading / auth state ───────────────────────────────────
  describe("authentication and redirect", () => {
    it("shows login prompt when not authenticated", () => {
      mockAuthState = { ...defaultAuthState, isAuthenticated: false, user: null as any, token: null as any };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Please log in to access AI-powered stock analysis.")).toBeInTheDocument();
      expect(screen.getByText("Log In")).toBeInTheDocument();
    });

    it("redirects to /login when login button is clicked", () => {
      mockAuthState = { ...defaultAuthState, isAuthenticated: false, user: null as any, token: null as any };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByText("Log In"));
      expect(mockPush).toHaveBeenCalledWith("/login");
    });

    it("does not show auth-layout when not authenticated", () => {
      mockAuthState = { ...defaultAuthState, isAuthenticated: false, user: null as any, token: null as any };
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByTestId("auth-layout")).not.toBeInTheDocument();
    });

    it("shows auth-layout when authenticated", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
    });
  });

  // ─── 3. Stock selection ────────────────────────────────────────
  describe("stock selection", () => {
    it("calls wsAnalysis.analyze when a symbol is selected", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", false, null);
    });

    it("hides empty state after selecting a symbol (when analyzing)", () => {
      wsMockState.status = "analyzing";
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.queryByText("Search for a Stock")).not.toBeInTheDocument();
    });

    it("passes selectedSymbol to TickerSearch", () => {
      wsMockState.result = fullAnalysisResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      const tickerSearch = screen.getByTestId("ticker-search");
      expect(tickerSearch).toBeInTheDocument();
    });

    it("can select different symbols sequentially", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", false, null);
      fireEvent.click(screen.getByTestId("select-msft"));
      expect(mockAnalyze).toHaveBeenCalledWith("MSFT", false, null);
    });
  });

  // ─── 4. Tab switching ─────────────────────────────────────────
  describe("tab switching", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("renders all five tab buttons when analysis is available", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByRole("tab", { name: /Overview/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /Fundamental/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /Technical/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /Sentiment/i })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: /AI Committee/i })).toBeInTheDocument();
    });

    it("overview tab is selected by default", () => {
      renderWithProviders(<AnalysisPage />);
      const overviewTab = screen.getByRole("tab", { name: /Overview/i });
      expect(overviewTab).toHaveAttribute("aria-selected", "true");
    });

    it("switches to fundamental tab on click", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByRole("tab", { name: /Fundamental/i })).toHaveAttribute("aria-selected", "true");
      expect(screen.getByRole("tab", { name: /Overview/i })).toHaveAttribute("aria-selected", "false");
    });

    it("switches to technical tab on click", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByRole("tab", { name: /Technical/i })).toHaveAttribute("aria-selected", "true");
    });

    it("switches to sentiment tab on click", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByRole("tab", { name: /Sentiment/i })).toHaveAttribute("aria-selected", "true");
    });

    it("switches to committee tab on click", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByRole("tab", { name: /AI Committee/i })).toHaveAttribute("aria-selected", "true");
    });

    it("tab panels have correct ARIA attributes", () => {
      renderWithProviders(<AnalysisPage />);
      const overviewPanel = screen.getByRole("tabpanel");
      expect(overviewPanel).toHaveAttribute("id", "tabpanel-overview");
      expect(overviewPanel).toHaveAttribute("aria-labelledby", "tab-overview");
    });

    it("switching tabs changes tabpanel content", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      const panel = screen.getByRole("tabpanel");
      expect(panel).toHaveAttribute("id", "tabpanel-fundamental");
    });
  });

  // ─── 5. Analysis results / verdict banner ─────────────────────
  describe("analysis results rendering", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("displays the AI verdict", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("AI Verdict")).toBeInTheDocument();
      expect(screen.getByText("BUY")).toBeInTheDocument();
    });

    it("displays confidence", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText(/Confidence: 82\.5%/)).toBeInTheDocument();
    });

    it("displays target price", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Target Price")).toBeInTheDocument();
      expect(screen.getByText("$210.00")).toBeInTheDocument();
    });

    it("displays stop loss price", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Stop Loss")).toBeInTheDocument();
      expect(screen.getByText("$170.00")).toBeInTheDocument();
    });

    it("displays overall score bar", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Overall Score")).toBeInTheDocument();
      // Score = ((0.65 + 1) * 50).toFixed(0) = "83"
      expect(screen.getByText("83/100")).toBeInTheDocument();
    });

    it("shows disclaimer text", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText(/This is not financial advice/)).toBeInTheDocument();
    });

    it("shows cached indicator when from_cache is true", () => {
      wsMockState.result = { ...fullAnalysisResult, from_cache: true };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText(/Cached/)).toBeInTheDocument();
    });

    it("shows Trade button with symbol", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText(/Trade AAPL/)).toBeInTheDocument();
    });

    it("clicking Trade navigates to trading page", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByText(/Trade AAPL/));
      expect(mockPush).toHaveBeenCalledWith("/trading?symbol=AAPL");
    });

    it("renders STRONG_BUY verdict correctly", () => {
      wsMockState.result = { ...fullAnalysisResult, action: "STRONG_BUY" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("STRONG BUY")).toBeInTheDocument();
    });

    it("renders SELL verdict correctly", () => {
      wsMockState.result = { ...fullAnalysisResult, action: "SELL" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("SELL")).toBeInTheDocument();
    });

    it("renders HOLD verdict correctly", () => {
      wsMockState.result = { ...fullAnalysisResult, action: "HOLD" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("HOLD")).toBeInTheDocument();
    });

    it("renders STRONG_SELL verdict correctly", () => {
      wsMockState.result = { ...fullAnalysisResult, action: "STRONG_SELL" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("STRONG SELL")).toBeInTheDocument();
    });
  });

  // ─── 6. Fundamental tab content ───────────────────────────────
  describe("fundamental tab rendering", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows verdict and confidence in fundamental tab", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      // BUY appears in both verdict banner and fundamental tab
      const buyElements = screen.getAllByText("BUY");
      expect(buyElements.length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText(/Confidence: 85\.0%/)).toBeInTheDocument();
    });

    it("shows upside potential", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText(/Upside: 25\.0%/)).toBeInTheDocument();
    });

    it("shows current price", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("$185.00")).toBeInTheDocument();
    });

    it("shows DCF value", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("Our DCF")).toBeInTheDocument();
      expect(screen.getByText("$220.00")).toBeInTheDocument();
    });

    it("shows DDM value", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("DDM Value")).toBeInTheDocument();
      expect(screen.getByText("$200.00")).toBeInTheDocument();
    });

    it("shows comparable value", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("Comparable")).toBeInTheDocument();
    });

    it("shows intrinsic value", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("Intrinsic Value")).toBeInTheDocument();
      expect(screen.getByText("$215.00")).toBeInTheDocument();
    });

    it("shows key financial ratios", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("pe ratio")).toBeInTheDocument();
      expect(screen.getByText("28.50")).toBeInTheDocument();
      expect(screen.getByText("pb ratio")).toBeInTheDocument();
      expect(screen.getByText("12.10")).toBeInTheDocument();
    });

    it("shows analysis summary", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("Apple shows strong fundamentals with solid revenue growth.")).toBeInTheDocument();
    });

    it("shows valuation models heading", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("Valuation Models")).toBeInTheDocument();
    });

    it("shows no data message when fundamental data is null", () => {
      const noFundResult = {
        ...fullAnalysisResult,
        analysis: { ...fullAnalysisResult.analysis, fundamental: null },
      };
      wsMockState.result = noFundResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText("No fundamental data")).toBeInTheDocument();
    });

    it("shows ETF message when verdict is ETF_INDEX", () => {
      const etfResult = {
        ...fullAnalysisResult,
        action: "ETF_INDEX",
        analysis: {
          ...fullAnalysisResult.analysis,
          fundamental: { verdict: "ETF_INDEX", confidence: 0, upside_potential: 0 },
        },
      };
      wsMockState.result = etfResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      expect(screen.getByText(/ETF\/Index Fund/)).toBeInTheDocument();
    });

    it("shows upside percentage in valuation models compared to current price", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      // DCF upside = (220/185 - 1) * 100 = 18.9%
      expect(screen.getByText("18.9%")).toBeInTheDocument();
    });
  });

  // ─── 7. Technical tab content ─────────────────────────────────
  describe("technical tab rendering", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows BULLISH signal for buy signal", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("BULLISH")).toBeInTheDocument();
    });

    it("shows confidence percentage", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("Confidence: 78.0%")).toBeInTheDocument();
    });

    it("shows technical indicators", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("rsi")).toBeInTheDocument();
      expect(screen.getByText("55.00")).toBeInTheDocument();
      expect(screen.getByText("macd")).toBeInTheDocument();
      expect(screen.getByText("1.23")).toBeInTheDocument();
    });

    it("shows support levels", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("Support Levels")).toBeInTheDocument();
      expect(screen.getByText("$175.00")).toBeInTheDocument();
      expect(screen.getByText("$168.00")).toBeInTheDocument();
    });

    it("shows resistance levels", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("Resistance Levels")).toBeInTheDocument();
      expect(screen.getByText("$195.00")).toBeInTheDocument();
      expect(screen.getByText("$205.00")).toBeInTheDocument();
    });

    it("shows detected patterns", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("Golden Cross")).toBeInTheDocument();
      expect(screen.getByText("Ascending Triangle")).toBeInTheDocument();
    });

    it("shows technical summary", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("Bullish technical setup with strong momentum.")).toBeInTheDocument();
    });

    it("shows BEARISH for sell signal", () => {
      const bearishResult = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          technical: { ...fullAnalysisResult.analysis.technical, signal: "sell" },
        },
      };
      wsMockState.result = bearishResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("BEARISH")).toBeInTheDocument();
    });

    it("shows NEUTRAL for neutral signal", () => {
      const neutralResult = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          technical: { ...fullAnalysisResult.analysis.technical, signal: "neutral" },
        },
      };
      wsMockState.result = neutralResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("NEUTRAL")).toBeInTheDocument();
    });

    it("shows no data message when technical data is null", () => {
      const noTechResult = {
        ...fullAnalysisResult,
        analysis: { ...fullAnalysisResult.analysis, technical: null },
      };
      wsMockState.result = noTechResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("No technical data")).toBeInTheDocument();
    });

    it("uses trend_strength when confidence is not present", () => {
      const tsResult = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          technical: {
            signal: "buy",
            trend_strength: 0.65,
          },
        },
      };
      wsMockState.result = tsResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      // 0.65 * 100 = 65.0
      expect(screen.getByText("Confidence: 65.0%")).toBeInTheDocument();
    });
  });

  // ─── 8. Sentiment tab content ─────────────────────────────────
  describe("sentiment tab rendering", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows overall sentiment", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("POSITIVE")).toBeInTheDocument();
    });

    it("shows sentiment score", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("Score")).toBeInTheDocument();
      // 0.72 * 100 = 72
      expect(screen.getByText("72%")).toBeInTheDocument();
    });

    it("shows news sentiment breakdown", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("News Sentiment")).toBeInTheDocument();
      expect(screen.getByText("65%")).toBeInTheDocument();
    });

    it("shows social sentiment breakdown", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("Social Sentiment")).toBeInTheDocument();
      expect(screen.getByText("80%")).toBeInTheDocument();
    });

    it("shows key topics", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("iPhone Sales")).toBeInTheDocument();
      expect(screen.getByText("AI Integration")).toBeInTheDocument();
      expect(screen.getByText("Services Revenue")).toBeInTheDocument();
    });

    it("shows recent headlines with title and source", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("Apple Reports Record Revenue")).toBeInTheDocument();
      expect(screen.getByText("Reuters")).toBeInTheDocument();
      expect(screen.getByText("New AI Features Coming to iPhone")).toBeInTheDocument();
      expect(screen.getByText("Bloomberg")).toBeInTheDocument();
    });

    it("shows string headlines (without source)", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("Apple stock rises on earnings beat")).toBeInTheDocument();
    });

    it("shows sentiment summary", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("Overall positive sentiment driven by strong earnings.")).toBeInTheDocument();
    });

    it("shows NEGATIVE sentiment variant", () => {
      const negResult = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          sentiment: { overall_sentiment: "NEGATIVE", sentiment_score: -0.3 },
        },
      };
      wsMockState.result = negResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("NEGATIVE")).toBeInTheDocument();
    });

    it("shows no data message when sentiment data is null", () => {
      const noSentResult = {
        ...fullAnalysisResult,
        analysis: { ...fullAnalysisResult.analysis, sentiment: null },
      };
      wsMockState.result = noSentResult;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("No sentiment data")).toBeInTheDocument();
    });
  });

  // ─── 9. Committee tab ─────────────────────────────────────────
  describe("committee tab rendering", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows committee intro", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByText("AI Investment Committee")).toBeInTheDocument();
    });

    it("shows action selection buttons (buy, sell, hold)", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByText("buy")).toBeInTheDocument();
      expect(screen.getByText("sell")).toBeInTheDocument();
      expect(screen.getByText("hold")).toBeInTheDocument();
    });

    it("shows context textarea", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByPlaceholderText(/Planning for 5-year hold/)).toBeInTheDocument();
    });

    it("shows convene button with symbol", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByText(/Convene AI Committee for AAPL/)).toBeInTheDocument();
    });

    it("shows Quick AI Opinion section", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByText("Quick AI Opinion")).toBeInTheDocument();
    });

    it("shows credits info", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByText(/Cost: 25 credits/)).toBeInTheDocument();
    });

    it("shows prompt when no symbol is selected", () => {
      wsMockState.result = { ...fullAnalysisResult };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /AI Committee/i }));
      expect(screen.getByText("Select a stock to convene the AI Committee")).toBeInTheDocument();
    });
  });

  // ─── 10. Error state ──────────────────────────────────────────
  describe("error state", () => {
    it("shows error message when analysis fails (WS error)", () => {
      wsMockState.status = "error";
      wsMockState.error = "Connection timed out";
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Analysis Failed")).toBeInTheDocument();
      expect(screen.getByText("Connection timed out")).toBeInTheDocument();
    });

    it("shows Try Again button on error", () => {
      wsMockState.status = "error";
      wsMockState.error = "Server error";
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Try Again")).toBeInTheDocument();
    });

    it("clicking Try Again triggers refresh via analyze", () => {
      wsMockState.status = "error";
      wsMockState.error = "Server error";
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByText("Try Again"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", true, null);
    });

    it("shows default error message when no specific error", () => {
      wsMockState.status = "error";
      wsMockState.error = null;
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Unable to complete analysis")).toBeInTheDocument();
    });

    it("does not show error state while analyzing", () => {
      wsMockState.status = "analyzing";
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByText("Analysis Failed")).not.toBeInTheDocument();
    });
  });

  // ─── 11. Watchlist toggle ─────────────────────────────────────
  describe("watchlist toggle", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows 'Add to Watchlist' button when not in watchlist", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("Add to Watchlist")).toBeInTheDocument();
    });

    it("adds stock to watchlist on click", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByText("Add to Watchlist"));
      expect(localStorageMock.setItem).toHaveBeenCalled();
      expect(mockToast.success).toHaveBeenCalledWith("Added to watchlist!");
    });

    it("shows 'In Watchlist' when already in watchlist", () => {
      localStorageMock.setItem("watchlist", JSON.stringify([{ symbol: "AAPL" }]));
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("In Watchlist")).toBeInTheDocument();
    });

    it("removes stock from watchlist when toggle clicked again", () => {
      localStorageMock.setItem("watchlist", JSON.stringify([{ symbol: "AAPL" }]));
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      fireEvent.click(screen.getByText("In Watchlist"));
      expect(screen.getByText("Add to Watchlist")).toBeInTheDocument();
    });

    it("handles corrupted localStorage gracefully", () => {
      localStorageMock.setItem("watchlist", "not-json{{{");
      localStorageMock.getItem = jest.fn((_key: string): string | null => "not-json{{{");
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("Add to Watchlist")).toBeInTheDocument();
    });
  });

  // ─── 12. WACC config (inside Fundamental tab) ───────────────
  describe("WACC config", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("renders WACCSettings inside Fundamental tab after analysis", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      // Switch to Fundamental tab
      fireEvent.click(screen.getByRole("tab", { name: /fundamental/i }));
      expect(screen.getByTestId("wacc-settings")).toBeInTheDocument();
    });

    it("WACC is not visible before analysis (not standalone)", () => {
      wsMockState.status = "idle";
      wsMockState.result = null;
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByTestId("wacc-settings")).not.toBeInTheDocument();
    });

    it("passes WACC override on refresh after configuring", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      // Switch to Fundamental tab → WACCSettings renders
      fireEvent.click(screen.getByRole("tab", { name: /fundamental/i }));
      act(() => {
        capturedWaccOnChange?.({ wacc_override: 0.09 });
      });
      mockAnalyze.mockClear();
      fireEvent.click(screen.getByText("Refresh Analysis"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", true, 0.09);
    });

    it("calculates WACC from component inputs on refresh", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      // Switch to Fundamental tab → WACCSettings renders
      fireEvent.click(screen.getByRole("tab", { name: /fundamental/i }));
      act(() => {
        capturedWaccOnChange?.({
          risk_free_rate: 0.04,
          beta: 1.2,
          equity_risk_premium: 0.05,
          cost_of_debt: 0.03,
          tax_rate: 0.21,
          debt_ratio: 0.3,
        });
      });
      mockAnalyze.mockClear();
      fireEvent.click(screen.getByText("Refresh Analysis"));
      // ke = 0.04 + 1.2 * 0.05 = 0.10
      // we = 0.7, wd = 0.3, kd = 0.03, tax = 0.21
      // WACC = 0.7 * 0.10 + 0.3 * 0.03 * (1 - 0.21) = 0.07 + 0.00711 = 0.07711
      const expectedWacc = 0.7 * 0.10 + 0.3 * 0.03 * (1 - 0.21);
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", true, expect.closeTo(expectedWacc, 5));
    });

    it("first analysis always passes null WACC (settings not yet configured)", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", false, null);
    });
  });

  // ─── 13. Refresh button ───────────────────────────────────────
  describe("refresh button", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows Refresh Analysis button when a symbol is selected", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("Refresh Analysis")).toBeInTheDocument();
    });

    it("clicking refresh re-triggers analysis with forceRefresh=true", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      mockAnalyze.mockClear();
      fireEvent.click(screen.getByText("Refresh Analysis"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", true, null);
    });

    it("refresh button is disabled while analyzing", () => {
      wsMockState.status = "analyzing";
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      const refreshBtn = screen.getByText("Refresh Analysis").closest("button");
      expect(refreshBtn).toBeDisabled();
    });

    it("does not show refresh button when no symbol selected", () => {
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByText("Refresh Analysis")).not.toBeInTheDocument();
    });

    it("refresh passes WACC config", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      // Switch to Fundamental tab so WACCSettings renders
      fireEvent.click(screen.getByRole("tab", { name: /fundamental/i }));
      act(() => {
        capturedWaccOnChange?.({ wacc_override: 0.11 });
      });
      mockAnalyze.mockClear();
      fireEvent.click(screen.getByText("Refresh Analysis"));
      expect(mockAnalyze).toHaveBeenCalledWith("AAPL", true, 0.11);
    });
  });

  // ─── 14. WebSocket analysis states ────────────────────────────
  describe("WebSocket analysis states", () => {
    it("shows analyzing UI when status is 'analyzing'", () => {
      wsMockState.status = "analyzing";
      wsMockState.progress = 45;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText(/Analyzing AAPL/)).toBeInTheDocument();
      expect(screen.getByText("45%")).toBeInTheDocument();
    });

    it("shows analyzing UI when status is 'connecting'", () => {
      wsMockState.status = "connecting";
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText(/Analyzing AAPL/)).toBeInTheDocument();
    });

    it("shows analyzing UI when status is 'connected'", () => {
      wsMockState.status = "connected";
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText(/Analyzing AAPL/)).toBeInTheDocument();
    });

    it("shows progress bar during analysis", () => {
      wsMockState.status = "analyzing";
      wsMockState.progress = 60;
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("Progress")).toBeInTheDocument();
      expect(screen.getByText("60%")).toBeInTheDocument();
    });

    it("shows phase cards during analysis", () => {
      wsMockState.status = "analyzing";
      wsMockState.currentPhase = "technical";
      wsMockState.phases = [
        { phase: "fundamental", progress: 100, message: "Done", partial_data: { verdict: "BUY" } },
      ];
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("Fundamental")).toBeInTheDocument();
      expect(screen.getByText("Technical")).toBeInTheDocument();
      expect(screen.getByText("Verdict")).toBeInTheDocument();
    });

    it("shows partial data preview for completed phases", () => {
      wsMockState.status = "analyzing";
      wsMockState.phases = [
        { phase: "fundamental", progress: 100, message: "Done", partial_data: { verdict: "BUY" } },
        { phase: "technical", progress: 100, message: "Done", partial_data: { signal: "BULLISH" } },
        { phase: "sentiment", progress: 100, message: "Done", partial_data: { news_count: 15 } },
      ];
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText("BUY")).toBeInTheDocument();
      expect(screen.getByText("BULLISH")).toBeInTheDocument();
      expect(screen.getByText("15 articles")).toBeInTheDocument();
    });

    it("shows results when status is 'complete'", () => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("AI Verdict")).toBeInTheDocument();
    });

    it("does not show analyzing UI when complete", () => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByText(/Analyzing/)).not.toBeInTheDocument();
    });

    it("shows description text during analysis", () => {
      wsMockState.status = "analyzing";
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      expect(screen.getByText(/AI agents are running/)).toBeInTheDocument();
    });
  });

  // ─── 15. REST fallback ────────────────────────────────────────
  describe("REST fallback", () => {
    it("onError callback triggers REST mutation as fallback", async () => {
      const { rerender } = renderWithProviders(<AnalysisPage />);
      // Select a symbol and allow re-render so onError closure captures selectedSymbol
      await act(async () => {
        fireEvent.click(screen.getByTestId("select-aapl"));
      });
      await act(async () => {
        capturedOnError?.("WebSocket connection failed");
      });
      // The mutation calls analysisApi.deep via mutationFn which destructures {symbol, forceRefresh, wacc}
      expect(mockDeep).toHaveBeenCalled();
      const callArgs = mockDeep.mock.calls[0];
      expect(callArgs[0]).toBe("AAPL");
    });

    it("onComplete callback resets mutation state", () => {
      renderWithProviders(<AnalysisPage />);
      act(() => {
        capturedOnComplete?.(fullAnalysisResult);
      });
      // Should not throw or crash
    });

    it("REST fallback only tried once (no infinite loop)", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      act(() => {
        capturedOnError?.("First failure");
      });
      mockDeep.mockClear();
      act(() => {
        capturedOnError?.("Second failure");
      });
      expect(mockDeep).not.toHaveBeenCalled();
    });

    it("REST fallback is reset when selecting a new symbol", async () => {
      renderWithProviders(<AnalysisPage />);
      await act(async () => {
        fireEvent.click(screen.getByTestId("select-aapl"));
      });
      await act(async () => {
        capturedOnError?.("First failure");
      });
      mockDeep.mockClear();
      await act(async () => {
        fireEvent.click(screen.getByTestId("select-msft"));
      });
      await act(async () => {
        capturedOnError?.("Second failure for new symbol");
      });
      expect(mockDeep).toHaveBeenCalled();
      const callArgs = mockDeep.mock.calls[0];
      expect(callArgs[0]).toBe("MSFT");
    });
  });

  // ─── 16. Overview tab (formerly Price chart) ─────────────────
  describe("overview tab rendering", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("renders overview tab content by default", () => {
      renderWithProviders(<AnalysisPage />);
      const panel = screen.getByRole("tabpanel");
      expect(panel).toHaveAttribute("id", "tabpanel-overview");
    });

    it("renders time range buttons (1M, 3M, 6M, 1Y) in technical tab", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      // Chart is now inside Technical tab
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("1M")).toBeInTheDocument();
      expect(screen.getByText("3M")).toBeInTheDocument();
      expect(screen.getByText("6M")).toBeInTheDocument();
      expect(screen.getByText("1Y")).toBeInTheDocument();
    });

    it("shows symbol in chart header", () => {
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByTestId("select-aapl"));
      const panel = screen.getByRole("tabpanel");
      expect(panel).toBeInTheDocument();
    });
  });

  // ─── 17. Live technical indicators ────────────────────────────
  describe("live technical indicators", () => {
    beforeEach(() => {
      wsMockState.status = "complete";
      wsMockState.result = fullAnalysisResult;
    });

    it("shows live indicator panel when technicalData is available", () => {
      wsMockState.technicalData = {
        symbol: "AAPL",
        signal: "BUY",
        rsi: 55.3,
        macd: 1.234,
        trend: "UPTREND",
        sma_20: 182.50,
        sma_50: 178.20,
        sma_200: 165.00,
        timestamp: "2026-02-16T12:00:00Z",
      };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Live Technical Indicators")).toBeInTheDocument();
    });

    it("displays signal, RSI, MACD, trend values", () => {
      wsMockState.technicalData = {
        symbol: "AAPL",
        signal: "BUY",
        rsi: 55.3,
        macd: 1.234,
        trend: "UPTREND",
        sma_20: 182.50,
        sma_50: 178.20,
        sma_200: 165.00,
      };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Signal")).toBeInTheDocument();
      expect(screen.getByText("RSI")).toBeInTheDocument();
      expect(screen.getByText("MACD")).toBeInTheDocument();
      expect(screen.getByText("Trend")).toBeInTheDocument();
      expect(screen.getByText("SMA 20")).toBeInTheDocument();
      expect(screen.getByText("SMA 50")).toBeInTheDocument();
      expect(screen.getByText("SMA 200")).toBeInTheDocument();
    });

    it("does not show live indicators when technicalData is null", () => {
      wsMockState.technicalData = null;
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByText("Live Technical Indicators")).not.toBeInTheDocument();
    });

    it("shows formatted SMA values with $ prefix", () => {
      wsMockState.technicalData = {
        symbol: "AAPL",
        signal: "BUY",
        rsi: 55.3,
        macd: 1.234,
        trend: "UPTREND",
        sma_20: 182.50,
        sma_50: 178.20,
        sma_200: 165.00,
      };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("$182.50")).toBeInTheDocument();
      expect(screen.getByText("$178.20")).toBeInTheDocument();
      expect(screen.getByText("$165.00")).toBeInTheDocument();
    });

    it("shows RSI value formatted to 1 decimal", () => {
      wsMockState.technicalData = {
        symbol: "AAPL",
        signal: "HOLD",
        rsi: 62.7892,
        macd: 0.5,
        trend: "SIDEWAYS",
      };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("62.8")).toBeInTheDocument();
    });

    it("shows — for missing indicator values", () => {
      wsMockState.technicalData = {
        symbol: "AAPL",
        signal: "BUY",
      };
      renderWithProviders(<AnalysisPage />);
      const dashes = screen.getAllByText("—");
      expect(dashes.length).toBeGreaterThan(0);
    });
  });

  // ─── 18. Edge cases ───────────────────────────────────────────
  describe("edge cases", () => {
    it("handles analysis with no target_price or stop_loss_price", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        target_price: null,
        stop_loss_price: null,
      };
      renderWithProviders(<AnalysisPage />);
      expect(screen.queryByText("Target Price")).not.toBeInTheDocument();
      expect(screen.queryByText("Stop Loss")).not.toBeInTheDocument();
    });

    it("handles analysis with zero overall_score", () => {
      wsMockState.status = "complete";
      wsMockState.result = { ...fullAnalysisResult, overall_score: 0 };
      renderWithProviders(<AnalysisPage />);
      // (0 + 1) * 50 = 50
      expect(screen.getByText("50/100")).toBeInTheDocument();
    });

    it("handles negative overall_score", () => {
      wsMockState.status = "complete";
      wsMockState.result = { ...fullAnalysisResult, overall_score: -0.5 };
      renderWithProviders(<AnalysisPage />);
      // (-0.5 + 1) * 50 = 25
      expect(screen.getByText("25/100")).toBeInTheDocument();
    });

    it("handles INSUFFICIENT_DATA verdict", () => {
      wsMockState.status = "complete";
      wsMockState.result = { ...fullAnalysisResult, action: "INSUFFICIENT_DATA" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("INSUFFICIENT DATA")).toBeInTheDocument();
    });

    it("handles unknown verdict gracefully", () => {
      wsMockState.status = "complete";
      wsMockState.result = { ...fullAnalysisResult, action: "UNKNOWN_VERDICT" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("UNKNOWN VERDICT")).toBeInTheDocument();
    });

    it("handles overall_confidence of 0", () => {
      wsMockState.status = "complete";
      wsMockState.result = { ...fullAnalysisResult, overall_confidence: 0 };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText(/Confidence: 0/)).toBeInTheDocument();
    });

    it("renders technical indicators with large numbers using suffixes", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          technical: {
            signal: "buy",
            confidence: 70,
            indicators: { obv: 1500000000, volume: 25000000 },
          },
        },
      };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText("1.50B")).toBeInTheDocument();
      expect(screen.getByText("25.00M")).toBeInTheDocument();
    });

    it("renders technical indicator object values as JSON", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          technical: {
            signal: "buy",
            confidence: 70,
            indicators: { complex: { value: 42, extra: true } },
          },
        },
      };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Technical/i }));
      expect(screen.getByText('{"value":42,"extra":true}')).toBeInTheDocument();
    });

    it("handles fundamental data with zero-value valuation models", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          fundamental: {
            ...fullAnalysisResult.analysis.fundamental,
            dcf_value: 0,
            ddm_value: 0,
          },
        },
      };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Fundamental/i }));
      const naElements = screen.getAllByText("N/A");
      expect(naElements.length).toBeGreaterThanOrEqual(2);
    });

    it("handles sentiment with BULLISH as overall_sentiment", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          sentiment: { overall_sentiment: "BULLISH", sentiment_score: 0.8 },
        },
      };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("BULLISH")).toBeInTheDocument();
    });

    it("handles sentiment with BEARISH as overall_sentiment", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          sentiment: { overall_sentiment: "BEARISH", sentiment_score: -0.5 },
        },
      };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("BEARISH")).toBeInTheDocument();
    });

    it("handles sentiment with no overall_sentiment (defaults to NEUTRAL)", () => {
      wsMockState.status = "complete";
      wsMockState.result = {
        ...fullAnalysisResult,
        analysis: {
          ...fullAnalysisResult.analysis,
          sentiment: { sentiment_score: 0 },
        },
      };
      renderWithProviders(<AnalysisPage />);
      fireEvent.click(screen.getByRole("tab", { name: /Sentiment/i }));
      expect(screen.getByText("NEUTRAL")).toBeInTheDocument();
    });

    it("handles analysis with no disclaimer gracefully", () => {
      wsMockState.status = "complete";
      wsMockState.result = { ...fullAnalysisResult, disclaimer: "" };
      renderWithProviders(<AnalysisPage />);
      expect(screen.getByText("Disclaimer:")).toBeInTheDocument();
    });
  });
});
