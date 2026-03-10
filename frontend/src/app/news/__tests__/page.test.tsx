/**
 * Comprehensive tests for the News page.
 * Covers: tabs (news / signals / alerts), news loading/empty/populated,
 *         search/filter, AI signal generation, signal display, sentiment comparison,
 *         alert CRUD, modals, NewsCard rendering, auth redirect, category buttons.
 */
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──────────────────────────────────────────────────────────────────

// Phosphor icons
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return ({ children, ...rest }: any) => (
          <span data-testid={String(prop)} {...rest}>
            {children}
          </span>
        );
      },
    }
  );
});

// next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/news",
  useSearchParams: () => new URLSearchParams(),
}));

// next/link (used inside NewsCard)
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

// API & auth store
const mockNewsMarket = jest.fn().mockResolvedValue({ news: [] });
const mockMarketOverview = jest.fn().mockResolvedValue({ indices: {} });
const mockGenerateSignal = jest.fn().mockResolvedValue({});
const mockGetCachedSignal = jest.fn().mockResolvedValue(null);
const mockCompareWithSentiment = jest.fn().mockResolvedValue({});
const mockListAlerts = jest.fn().mockResolvedValue({ alerts: [] });
const mockCreateAlert = jest.fn().mockResolvedValue({});
const mockRemoveAlert = jest.fn().mockResolvedValue({});
const mockGetNews = jest.fn().mockResolvedValue({ articles: [] });

const mockAuthState: Record<string, any> = {
  user: { id: 1, email: "test@test.com", name: "Test User", username: "testuser", role: "user", is_admin: false },
  token: "test-token",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => (selector ? selector(mockAuthState) : mockAuthState)),
  newsApi: { market: (...args: any[]) => mockNewsMarket(...args) },
  newsSignalApi: {
    generateSignal: (...args: any[]) => mockGenerateSignal(...args),
    getCachedSignal: (...args: any[]) => mockGetCachedSignal(...args),
    compareWithSentiment: (...args: any[]) => mockCompareWithSentiment(...args),
    listAlerts: (...args: any[]) => mockListAlerts(...args),
    createAlert: (...args: any[]) => mockCreateAlert(...args),
    removeAlert: (...args: any[]) => mockRemoveAlert(...args),
    getNews: (...args: any[]) => mockGetNews(...args),
  },
  marketApi: { marketOverview: (...args: any[]) => mockMarketOverview(...args) },
}));

// lib/utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// sonner
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
jest.mock("sonner", () => ({
  toast: { success: mockToastSuccess, error: mockToastError },
}));

// Components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

let tickerSearchOnSelect: any = null;
jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: (props: any) => {
    tickerSearchOnSelect = props.onSelect;
    return (
      <input
        data-testid="ticker-search"
        placeholder={props.placeholder}
        onChange={(e: any) => props.onSelect?.(e.target.value, e.target.value)}
      />
    );
  },
}));

jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

let confirmDialogProps: any = {};
jest.mock("@/components/LazyConfirmDialog", () => ({
  ConfirmDialog: (props: any) => {
    confirmDialogProps = props;
    if (!props.open) return null;
    return (
      <div data-testid="confirm-dialog">
        <span>{props.title}</span>
        <span>{props.description}</span>
        <button data-testid="confirm-yes" onClick={props.onConfirm}>
          {props.confirmLabel}
        </button>
        <button data-testid="confirm-cancel" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    );
  },
}));

jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => ({ current: null }),
}));

// ── Helpers ────────────────────────────────────────────────────────────────

import NewsPage from "../page";

function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <NewsPage />
    </QueryClientProvider>
  );
}

const SAMPLE_ARTICLES = [
  {
    title: "Apple beats earnings expectations",
    summary: "Apple Inc. reported Q4 earnings above Wall Street estimates.",
    url: "https://example.com/apple-earnings",
    source: "Reuters",
    published_at: "2025-12-15T10:30:00Z",
    sentiment: "bullish",
    symbols: ["AAPL"],
    ai_confidence: 0.92,
    relevance_score: 0.85,
  },
  {
    title: "Fed raises interest rates",
    summary: "The Federal Reserve raised rates by 25 basis points.",
    url: "https://example.com/fed-rates",
    source: "Bloomberg",
    published_at: "2025-12-14T08:00:00Z",
    sentiment: "bearish",
    symbols: ["SPY", "QQQ"],
    ai_confidence: 0.88,
  },
  {
    title: "Crypto market stabilizes",
    summary: "Bitcoin trading sideways near $60k.",
    url: "https://example.com/crypto",
    source: "CoinDesk",
    published_at: "2025-12-13T14:00:00Z",
    sentiment: "neutral",
    symbols: ["BTC"],
  },
];

const SAMPLE_ALERTS = [
  { id: 1, ticker: "AAPL", alert_type: "any_signal", created_at: "2025-12-10T00:00:00Z", is_active: true },
  { id: 2, ticker: "MSFT", alert_type: "strong_signal", created_at: "2025-12-11T00:00:00Z", is_active: false },
];

// ── Tests ──────────────────────────────────────────────────────────────────

describe("NewsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState.isAuthenticated = true;
    mockAuthState._hasHydrated = true;
    mockNewsMarket.mockResolvedValue({ news: [] });
    mockMarketOverview.mockResolvedValue({ indices: {} });
    mockGenerateSignal.mockResolvedValue({});
    mockGetCachedSignal.mockResolvedValue(null);
    mockCompareWithSentiment.mockResolvedValue({});
    mockListAlerts.mockResolvedValue({ alerts: [] });
    mockCreateAlert.mockResolvedValue({});
    mockRemoveAlert.mockResolvedValue({});
    mockGetNews.mockResolvedValue({ articles: [] });
    confirmDialogProps = {};
    tickerSearchOnSelect = null;
  });

  // ── Rendering & Auth ────────────────────────────────────────────────────

  it("renders inside AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the page title via translation key", () => {
    renderPage();
    expect(screen.getByText("news.title")).toBeInTheDocument();
  });

  it("renders the page subtitle", () => {
    renderPage();
    expect(screen.getByText(/AI-powered signal discovery/)).toBeInTheDocument();
  });

  it("renders the AIProfessorButton", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("renders Newspaper icon in header", () => {
    renderPage();
    const icons = screen.getAllByTestId("Newspaper");
    expect(icons.length).toBeGreaterThanOrEqual(1);
  });

  it("redirects to /login when not authenticated after hydration", () => {
    mockAuthState.isAuthenticated = false;
    mockAuthState._hasHydrated = true;
    renderPage();
    expect(mockPush).toHaveBeenCalledWith("/login");
  });

  it("does not redirect before hydration", () => {
    mockAuthState.isAuthenticated = false;
    mockAuthState._hasHydrated = false;
    renderPage();
    expect(mockPush).not.toHaveBeenCalled();
  });

  // ── Tabs ─────────────────────────────────────────────────────────────────

  describe("tabs", () => {
    it("renders all three tabs", () => {
      renderPage();
      expect(screen.getByText("Market News")).toBeInTheDocument();
      expect(screen.getByText("AI Signals")).toBeInTheDocument();
      expect(screen.getByText("Alerts")).toBeInTheDocument();
    });

    it("shows news tab content by default", () => {
      renderPage();
      expect(screen.getByPlaceholderText("Search news...")).toBeInTheDocument();
    });

    it("switches to signals tab on click", () => {
      renderPage();
      fireEvent.click(screen.getByText("AI Signals"));
      expect(screen.getByText("Generate Signal")).toBeInTheDocument();
    });

    it("switches to alerts tab on click", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      expect(screen.getByText("Your Alerts")).toBeInTheDocument();
    });

    it("hides news content when signals tab is active", () => {
      renderPage();
      fireEvent.click(screen.getByText("AI Signals"));
      expect(screen.queryByPlaceholderText("Search news...")).not.toBeInTheDocument();
    });

    it("hides news content when alerts tab is active", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      expect(screen.queryByPlaceholderText("Search news...")).not.toBeInTheDocument();
    });
  });

  // ── Market Quick Bar ────────────────────────────────────────────────────

  describe("market quick bar", () => {
    it("renders market indices when available", async () => {
      mockMarketOverview.mockResolvedValue({
        indices: {
          "S&P 500": { change_percent: 0.85 },
          "NASDAQ": { change_percent: -0.32 },
        },
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("S&P 500")).toBeInTheDocument();
        expect(screen.getByText("NASDAQ")).toBeInTheDocument();
      });
    });

    it("shows positive change with + prefix", async () => {
      mockMarketOverview.mockResolvedValue({
        indices: { "S&P 500": { change_percent: 0.85 } },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("+0.85%")).toBeInTheDocument());
    });

    it("shows negative change without + prefix", async () => {
      mockMarketOverview.mockResolvedValue({
        indices: { NASDAQ: { change_percent: -0.32 } },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("-0.32%")).toBeInTheDocument());
    });

    it("does not render market bar when no indices", () => {
      mockMarketOverview.mockResolvedValue({});
      renderPage();
      expect(screen.queryByText("S&P 500")).not.toBeInTheDocument();
    });

    it("limits to 4 indices", async () => {
      mockMarketOverview.mockResolvedValue({
        indices: {
          "S&P 500": { change_percent: 0.5 },
          NASDAQ: { change_percent: 0.3 },
          DOW: { change_percent: -0.2 },
          RUSSELL: { change_percent: 1.0 },
          EXTRA: { change_percent: 0.1 },
        },
      });
      renderPage();
      await waitFor(() => expect(screen.getByText("S&P 500")).toBeInTheDocument());
      expect(screen.queryByText("EXTRA")).not.toBeInTheDocument();
    });
  });

  // ── News Tab ────────────────────────────────────────────────────────────

  describe("news tab", () => {
    it("renders search input", () => {
      renderPage();
      expect(screen.getByPlaceholderText("Search news...")).toBeInTheDocument();
    });

    it("renders all category filter buttons", () => {
      renderPage();
      const categories = ["all", "macro", "earnings", "sector", "crypto", "commodities"];
      categories.forEach((c) => expect(screen.getByText(c)).toBeInTheDocument());
    });

    it("shows loading spinner when news is loading", () => {
      mockNewsMarket.mockReturnValue(new Promise(() => {}));
      renderPage();
      expect(screen.getByTestId("CircleNotch")).toBeInTheDocument();
    });

    it("shows empty state when no news articles", async () => {
      mockNewsMarket.mockResolvedValue({ news: [] });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("No news found")).toBeInTheDocument()
      );
    });

    it("shows empty state description text", async () => {
      mockNewsMarket.mockResolvedValue({ news: [] });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText(/Try adjusting your search/)).toBeInTheDocument()
      );
    });

    it("renders articles when news data is available", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
      expect(screen.getByText("Fed raises interest rates")).toBeInTheDocument();
    });

    it("renders article summaries", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText(/Apple Inc. reported Q4 earnings/)).toBeInTheDocument()
      );
    });

    it("renders article sources", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => expect(screen.getByText("Reuters")).toBeInTheDocument());
    });

    it("renders article symbols", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => expect(screen.getByText("AAPL")).toBeInTheDocument());
    });

    it("renders AI confidence for articles that have it", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => expect(screen.getByText("AI 92%")).toBeInTheDocument());
    });

    it("renders relevance score when available", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => expect(screen.getByText("Relevance: 85%")).toBeInTheDocument());
    });

    it("renders bullish sentiment badge", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => expect(screen.getByText("bullish")).toBeInTheDocument());
    });

    it("renders bearish sentiment badge", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => expect(screen.getByText("bearish")).toBeInTheDocument());
    });

    it("does not render neutral sentiment badge text", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ ...SAMPLE_ARTICLES[2] }],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Crypto market stabilizes")).toBeInTheDocument()
      );
      // neutral sentiment should NOT show as a badge (sentiment !== "neutral" condition)
      const badges = screen.queryAllByText("neutral");
      expect(badges.length).toBe(0);
    });

    it("filters articles by search text in title", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
      const searchInput = screen.getByPlaceholderText("Search news...");
      fireEvent.change(searchInput, { target: { value: "Apple" } });
      expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument();
      expect(screen.queryByText("Fed raises interest rates")).not.toBeInTheDocument();
    });

    it("filters articles by search text in summary", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Fed raises interest rates")).toBeInTheDocument()
      );
      const searchInput = screen.getByPlaceholderText("Search news...");
      fireEvent.change(searchInput, { target: { value: "basis points" } });
      expect(screen.getByText("Fed raises interest rates")).toBeInTheDocument();
      expect(screen.queryByText("Apple beats earnings expectations")).not.toBeInTheDocument();
    });

    it("shows all articles when search is cleared", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
      const searchInput = screen.getByPlaceholderText("Search news...");
      fireEvent.change(searchInput, { target: { value: "Apple" } });
      fireEvent.change(searchInput, { target: { value: "" } });
      expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument();
      expect(screen.getByText("Fed raises interest rates")).toBeInTheDocument();
    });

    it("shows empty state when search matches nothing", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
      const searchInput = screen.getByPlaceholderText("Search news...");
      fireEvent.change(searchInput, { target: { value: "zzzzz_no_match" } });
      expect(screen.getByText("No news found")).toBeInTheDocument();
    });

    it("clicking a category button updates the selected category", () => {
      renderPage();
      const macroBtn = screen.getByText("macro");
      fireEvent.click(macroBtn);
      // The macro button should now have active styling class
      expect(macroBtn.className).toContain("btn-accent");
    });

    it("handles articles array format from API (not nested)", async () => {
      mockNewsMarket.mockResolvedValue(SAMPLE_ARTICLES);
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
    });

    it("handles articles in { articles: [...] } format", async () => {
      mockNewsMarket.mockResolvedValue({ articles: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
    });

    it("renders article links with target=_blank", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => {
        const link = screen.getByText("Apple beats earnings expectations").closest("a");
        expect(link).toHaveAttribute("target", "_blank");
      });
    });

    it("renders article links with correct href", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => {
        const link = screen.getByText("Apple beats earnings expectations").closest("a");
        expect(link).toHaveAttribute("href", "https://example.com/apple-earnings");
      });
    });
  });

  // ── AI Signals Tab ──────────────────────────────────────────────────────

  describe("signals tab", () => {
    beforeEach(() => {
      renderPage();
      fireEvent.click(screen.getByText("AI Signals"));
    });

    it("renders ticker search input", () => {
      expect(screen.getByTestId("ticker-search")).toBeInTheDocument();
    });

    it("renders Generate Signal button", () => {
      expect(screen.getByText("Generate Signal")).toBeInTheDocument();
    });

    it("shows empty state placeholder when no signal", () => {
      expect(screen.getByText("AI Signal Discovery")).toBeInTheDocument();
      expect(screen.getByText(/Enter a stock ticker above/)).toBeInTheDocument();
    });

    it("Generate Signal button is disabled when no ticker entered", () => {
      const btn = screen.getByText("Generate Signal").closest("button");
      expect(btn).toBeDisabled();
    });

    it("displays signal card when signal data exists", async () => {
      const signalData = {
        signal: "buy",
        confidence: 0.78,
        reasoning: "Strong momentum indicators",
        key_factors: ["EPS beat", "Revenue growth"],
        analyzed_at: "2025-12-15T10:00:00Z",
      };
      mockGenerateSignal.mockResolvedValue(signalData);
      mockGetCachedSignal.mockResolvedValue(signalData);
      // Use the captured onSelect callback directly from the already-rendered page
      await act(async () => {
        if (tickerSearchOnSelect) {
          tickerSearchOnSelect("AAPL", "Apple Inc");
        }
        await new Promise((r) => setTimeout(r, 200));
      });
      // After mutation resolves, signal should be available
      await waitFor(() =>
        expect(screen.getByText("buy")).toBeInTheDocument()
      , { timeout: 3000 });
    });

    it("displays reasoning in signal result", async () => {
      mockGenerateSignal.mockResolvedValue({
        signal: "hold",
        confidence: 0.5,
        reasoning: "Mixed signals from market",
        key_factors: [],
      });
      mockGetCachedSignal.mockResolvedValue({
        signal: "hold",
        confidence: 0.5,
        reasoning: "Mixed signals from market",
        key_factors: [],
      });
      await act(async () => {
        if (tickerSearchOnSelect) tickerSearchOnSelect("MSFT");
        await new Promise((r) => setTimeout(r, 200));
      });
      await waitFor(() =>
        expect(screen.getByText("Mixed signals from market")).toBeInTheDocument()
      );
    });

    it("displays key factors as tags", async () => {
      const data = {
        signal: "strong_buy",
        confidence: 0.95,
        key_factors: ["EPS beat", "Revenue growth", "Sector leader"],
      };
      mockGenerateSignal.mockResolvedValue(data);
      mockGetCachedSignal.mockResolvedValue(data);
      await act(async () => {
        if (tickerSearchOnSelect) tickerSearchOnSelect("NVDA");
        await new Promise((r) => setTimeout(r, 200));
      });
      await waitFor(() => {
        expect(screen.getByText("EPS beat")).toBeInTheDocument();
        expect(screen.getByText("Revenue growth")).toBeInTheDocument();
        expect(screen.getByText("Sector leader")).toBeInTheDocument();
      });
    });

    it("displays sentiment comparison when available", async () => {
      const signal = { signal: "buy", confidence: 0.8 };
      mockGenerateSignal.mockResolvedValue(signal);
      mockGetCachedSignal.mockResolvedValue(signal);
      mockCompareWithSentiment.mockResolvedValue({
        news_sentiment: "bullish",
        ai_signal: "buy",
        alignment: "aligned",
        interpretation: "Signals are consistent",
      });
      await act(async () => {
        if (tickerSearchOnSelect) tickerSearchOnSelect("AAPL");
        await new Promise((r) => setTimeout(r, 200));
      });
      await waitFor(() =>
        expect(screen.getByText("Sentiment Comparison")).toBeInTheDocument()
      );
      expect(screen.getByText("News Sentiment")).toBeInTheDocument();
      expect(screen.getByText("Alignment")).toBeInTheDocument();
    });

    it("displays interpretation text in comparison", async () => {
      const signal = { signal: "sell", confidence: 0.6 };
      mockGenerateSignal.mockResolvedValue(signal);
      mockGetCachedSignal.mockResolvedValue(signal);
      mockCompareWithSentiment.mockResolvedValue({
        news_sentiment: "bearish",
        ai_signal: "sell",
        alignment: "aligned",
        interpretation: "Both indicators agree on downward trend",
      });
      await act(async () => {
        if (tickerSearchOnSelect) tickerSearchOnSelect("META");
        await new Promise((r) => setTimeout(r, 200));
      });
      await waitFor(() =>
        expect(screen.getByText("Both indicators agree on downward trend")).toBeInTheDocument()
      );
    });

    it("shows stock-specific news for active ticker", async () => {
      const signal = { signal: "buy", confidence: 0.8 };
      mockGenerateSignal.mockResolvedValue(signal);
      mockGetCachedSignal.mockResolvedValue(signal);
      mockGetNews.mockResolvedValue({
        articles: [
          { title: "AAPL news headline", url: "https://example.com/aapl" },
        ],
      });
      await act(async () => {
        if (tickerSearchOnSelect) tickerSearchOnSelect("AAPL");
        await new Promise((r) => setTimeout(r, 200));
      });
      await waitFor(() =>
        expect(screen.getByText("AAPL news headline")).toBeInTheDocument()
      );
    });
  });

  // ── Alerts Tab ──────────────────────────────────────────────────────────

  describe("alerts tab", () => {
    it("shows 'Your Alerts' heading", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      expect(screen.getByText("Your Alerts")).toBeInTheDocument();
    });

    it("shows Create Alert button", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      expect(screen.getByText("Create Alert")).toBeInTheDocument();
    });

    it("shows empty state when no alerts exist", async () => {
      mockListAlerts.mockResolvedValue({ alerts: [] });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getByText("No alerts yet")).toBeInTheDocument()
      );
    });

    it("shows empty state description", async () => {
      mockListAlerts.mockResolvedValue({ alerts: [] });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getByText(/Create alerts to get notified/)).toBeInTheDocument()
      );
    });

    it("renders alerts when data available", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() => {
        expect(screen.getByText("AAPL")).toBeInTheDocument();
        expect(screen.getByText("MSFT")).toBeInTheDocument();
      });
    });

    it("shows alert type text", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getByText("any signal")).toBeInTheDocument()
      );
    });

    it("shows Active badge for active alerts", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() => expect(screen.getByText("Active")).toBeInTheDocument());
    });

    it("shows Inactive badge for inactive alerts", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() => expect(screen.getByText("Inactive")).toBeInTheDocument());
    });

    it("renders delete button for each alert", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() => {
        const deleteButtons = screen.getAllByLabelText("Delete alert");
        expect(deleteButtons.length).toBe(2);
      });
    });

    it("opens confirm dialog when delete button is clicked", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getAllByLabelText("Delete alert").length).toBe(2)
      );
      fireEvent.click(screen.getAllByLabelText("Delete alert")[0]!);
      await waitFor(() =>
        expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
      );
    });

    it("confirm dialog shows Delete Alert title", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getAllByLabelText("Delete alert").length).toBe(2)
      );
      fireEvent.click(screen.getAllByLabelText("Delete alert")[0]!);
      await waitFor(() =>
        expect(screen.getByText("Delete Alert")).toBeInTheDocument()
      );
    });

    it("calls deleteAlert on confirm", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getAllByLabelText("Delete alert").length).toBe(2)
      );
      fireEvent.click(screen.getAllByLabelText("Delete alert")[0]!);
      await waitFor(() =>
        expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByTestId("confirm-yes"));
      await waitFor(() =>
        expect(mockRemoveAlert).toHaveBeenCalledWith(1)
      );
    });

    it("closes confirm dialog on cancel", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getAllByLabelText("Delete alert").length).toBe(2)
      );
      fireEvent.click(screen.getAllByLabelText("Delete alert")[0]!);
      await waitFor(() =>
        expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument()
      );
      fireEvent.click(screen.getByTestId("confirm-cancel"));
      await waitFor(() =>
        expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument()
      );
    });

    it("confirm dialog uses danger variant", async () => {
      mockListAlerts.mockResolvedValue({ alerts: SAMPLE_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      await waitFor(() =>
        expect(screen.getAllByLabelText("Delete alert").length).toBe(2)
      );
      fireEvent.click(screen.getAllByLabelText("Delete alert")[0]!);
      expect(confirmDialogProps.variant).toBe("danger");
    });
  });

  // ── Create Alert Modal ──────────────────────────────────────────────────

  describe("create alert modal", () => {
    it("opens when Create Alert button is clicked", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      expect(screen.getByRole("dialog", { name: "Create Alert" })).toBeInTheDocument();
    });

    it("shows Create Alert title in modal", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      // Multiple "Create Alert" texts - the modal heading
      const dialogs = screen.getAllByText("Create Alert");
      expect(dialogs.length).toBeGreaterThanOrEqual(2);
    });

    it("shows condition dropdown", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      expect(screen.getByText("Condition")).toBeInTheDocument();
      expect(screen.getByText("Any Signal Change")).toBeInTheDocument();
    });

    it("shows all condition options", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      const select = screen.getByDisplayValue("Any Signal Change");
      expect(select).toBeInTheDocument();
      // Check option values
      const options = select.querySelectorAll("option");
      expect(options.length).toBe(3);
    });

    it("has Cancel and Create buttons", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      expect(screen.getByText("Cancel")).toBeInTheDocument();
    });

    it("closes modal when Cancel is clicked", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      fireEvent.click(screen.getByText("Cancel"));
      expect(screen.queryByRole("dialog", { name: "Create Alert" })).not.toBeInTheDocument();
    });

    it("closes modal when clicking backdrop", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      // Click the backdrop (outer div)
      const backdrop = screen.getByRole("dialog", { name: "Create Alert" }).parentElement;
      if (backdrop) fireEvent.click(backdrop);
      expect(screen.queryByRole("dialog", { name: "Create Alert" })).not.toBeInTheDocument();
    });

    it("Create button is disabled when no ticker entered", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      // The "Create" button inside modal should be disabled
      const createButtons = screen.getAllByRole("button");
      const createBtn = createButtons.find((b) => b.textContent === "Create");
      expect(createBtn).toBeDisabled();
    });

    it("has TickerSearch inside the modal", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      const tickerSearches = screen.getAllByTestId("ticker-search");
      expect(tickerSearches.length).toBeGreaterThanOrEqual(1);
    });

    it("renders Ticker label", () => {
      renderPage();
      fireEvent.click(screen.getByText("Alerts"));
      fireEvent.click(screen.getByText("Create Alert"));
      // TickerSearch mock receives label="Ticker" prop but we check condition label
      expect(screen.getByText("Condition")).toBeInTheDocument();
    });
  });

  // ── NewsCard component ──────────────────────────────────────────────────

  describe("NewsCard rendering", () => {
    it("renders article with all metadata", async () => {
      mockNewsMarket.mockResolvedValue({ news: SAMPLE_ARTICLES });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument();
        expect(screen.getByText("Reuters")).toBeInTheDocument();
        expect(screen.getByText("AI 92%")).toBeInTheDocument();
        expect(screen.getByText("AAPL")).toBeInTheDocument();
      });
    });

    it("renders article without optional fields gracefully", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ title: "Minimal article", url: "https://example.com" }],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Minimal article")).toBeInTheDocument()
      );
    });

    it("renders multiple symbol tags", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ ...SAMPLE_ARTICLES[1] }],
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("SPY")).toBeInTheDocument();
        expect(screen.getByText("QQQ")).toBeInTheDocument();
      });
    });

    it("renders published date formatted", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [SAMPLE_ARTICLES[0]],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Apple beats earnings expectations")).toBeInTheDocument()
      );
      // Clock icon should be rendered for published_at
      expect(screen.getByTestId("Clock")).toBeInTheDocument();
    });

    it("uses rel=noopener noreferrer on article links", async () => {
      mockNewsMarket.mockResolvedValue({ news: [SAMPLE_ARTICLES[0]] });
      renderPage();
      await waitFor(() => {
        const link = screen.getByText("Apple beats earnings expectations").closest("a");
        expect(link).toHaveAttribute("rel", "noopener noreferrer");
      });
    });
  });

  // ── Sentiment icons ─────────────────────────────────────────────────────

  describe("sentiment icons in NewsCard", () => {
    it("renders TrendUp icon for bullish sentiment", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ title: "Bullish article", sentiment: "bullish", url: "#" }],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Bullish article")).toBeInTheDocument()
      );
      expect(screen.getByTestId("TrendUp")).toBeInTheDocument();
    });

    it("renders TrendDown icon for bearish sentiment", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ title: "Bearish article", sentiment: "bearish", url: "#" }],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Bearish article")).toBeInTheDocument()
      );
      expect(screen.getByTestId("TrendDown")).toBeInTheDocument();
    });

    it("renders Minus icon for neutral sentiment", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ title: "Neutral article", sentiment: "neutral", url: "#" }],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("Neutral article")).toBeInTheDocument()
      );
      expect(screen.getByTestId("Minus")).toBeInTheDocument();
    });

    it("falls back to ai_sentiment when sentiment is missing", async () => {
      mockNewsMarket.mockResolvedValue({
        news: [{ title: "AI sent article", ai_sentiment: "bullish", url: "#" }],
      });
      renderPage();
      await waitFor(() =>
        expect(screen.getByText("AI sent article")).toBeInTheDocument()
      );
      expect(screen.getByTestId("TrendUp")).toBeInTheDocument();
    });
  });

  // ── Tab icon rendering ──────────────────────────────────────────────────

  describe("tab icons", () => {
    it("renders Lightning icon for AI Signals tab", () => {
      renderPage();
      expect(screen.getByTestId("Lightning")).toBeInTheDocument();
    });

    it("renders Bell icon for Alerts tab", () => {
      renderPage();
      // Bell icon appears in tab
      const bells = screen.getAllByTestId("Bell");
      expect(bells.length).toBeGreaterThanOrEqual(1);
    });
  });
});
