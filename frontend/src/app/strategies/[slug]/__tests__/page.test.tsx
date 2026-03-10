/**
 * Tests for Strategy Detail [slug] page (server component wrapper + StrategyDetailClient).
 */
import React from "react";
import { render, screen, waitFor, fireEvent, act } from "@testing-library/react";

// ── Mock Phosphor Icons ──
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

// ── Mock next/link ──
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>{children}</a>
  );
});

// ── Mock next/navigation ──
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/strategies/value-investing",
  useSearchParams: () => new URLSearchParams(),
}));

// ── Mock @/lib/api ──
jest.mock("@/lib/api", () => ({
  strategyApi: { backtest: jest.fn(() => Promise.resolve({})) },
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "t@t.com", username: "tester", role: "user" },
      token: "tok",
      isAuthenticated: true,
      isHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
}));

// ── Mock @/lib/utils ──
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${(v * 100).toFixed(1)}%`,
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

// ── Mock BacktestWidget ──
jest.mock("@/components/BacktestWidget", () => {
  return function MockBacktestWidget(props: any) {
    return <div data-testid="backtest-widget" data-strategy-id={props.strategyId} />;
  };
});

// ── Helpers ──
import StrategyDetailClient from "../StrategyDetailClient";

const STRATEGY_DATA = {
  strategy_id: 1,
  name: "Value Investing",
  slug: "value-investing",
  category: "value",
  sub_category: "deep_value",
  description: "Buy undervalued stocks",
  detailed_description: "Detailed explanation of value investing strategy.",
  risk_level: "moderate",
  time_horizon: "long_term",
  best_market_condition: "bear_market",
  expected_annual_return: 0.12,
  expected_volatility: 0.15,
  expected_sharpe_ratio: 0.8,
  expected_max_drawdown: 0.25,
  expected_sortino_ratio: 1.1,
  minimum_capital: 5000,
  suitable_for_beginners: true,
  requires_active_management: false,
  rebalance_frequency: "quarterly",
  tax_efficiency: "moderate",
  author: "Benjamin Graham",
  source: "The Intelligent Investor",
  factors: ["value", "quality"],
  asset_classes: ["US Equities"],
  is_active: true,
};

const ALIGNED_STOCKS = {
  aligned_stocks: [
    {
      ticker: "BRK.B",
      company_name: "Berkshire Hathaway",
      alignment_score: 92,
      alignment_strength: "strong",
      reasons: ["Low P/E ratio", "High book value"],
    },
    {
      ticker: "JPM",
      company_name: "JPMorgan Chase",
      alignment_score: 78,
      alignment_strength: "moderate",
      reasons: ["Undervalued relative to peers"],
    },
  ],
};

const BOOKS = [
  {
    id: 1,
    title: "The Intelligent Investor",
    author: "Benjamin Graham",
    description: "Classic guide to value investing",
    cover_image_url: "https://example.com/cover.jpg",
    amazon_affiliate_url: "https://amazon.com/book1",
    amazon_asin: "B000FC12C8",
    display_order: 1,
    click_count: 42,
  },
  {
    id: 2,
    title: "Security Analysis",
    author: "Benjamin Graham",
    description: null,
    cover_image_url: null,
    amazon_affiliate_url: null,
    amazon_asin: null,
    display_order: 2,
    click_count: 10,
  },
];

// Set up global fetch mock
const mockFetch = jest.fn();
(global as any).fetch = mockFetch;

function setupFetchSuccess() {
  mockFetch.mockImplementation((url: string, opts?: any) => {
    if (url.includes("/aligned-stocks")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve(ALIGNED_STOCKS) });
    }
    if (url.includes("/books")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve(BOOKS) });
    }
    if (url.includes("/click")) {
      return Promise.resolve({ ok: true, json: () => Promise.resolve({}) });
    }
    // Strategy detail
    return Promise.resolve({ ok: true, json: () => Promise.resolve(STRATEGY_DATA) });
  });
}

function setupFetchError() {
  mockFetch.mockImplementation(() => Promise.resolve({ ok: false, status: 404 }));
}

function setupFetchNetworkError() {
  mockFetch.mockImplementation(() => Promise.reject(new Error("Network error")));
}

describe("StrategyDetailClient", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ── Loading state ──
  it("shows loading skeleton initially", () => {
    // Make fetch hang
    mockFetch.mockImplementation(() => new Promise(() => {}));
    render(<StrategyDetailClient slug="value-investing" />);
    const pulses = document.querySelectorAll(".shimmer");
    expect(pulses.length).toBeGreaterThan(0);
  });

  // ── Error state ──
  it("shows error state when API returns 404", async () => {
    setupFetchError();
    render(<StrategyDetailClient slug="nonexistent" />);
    await waitFor(() => {
      expect(screen.getByText("Strategy Not Found")).toBeInTheDocument();
    });
  });

  it("shows error state on network failure", async () => {
    setupFetchNetworkError();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Strategy Not Found")).toBeInTheDocument();
    });
  });

  it("shows a Back to Strategies link on error", async () => {
    setupFetchError();
    render(<StrategyDetailClient slug="nonexistent" />);
    await waitFor(() => {
      expect(screen.getByText("Back to Strategies")).toBeInTheDocument();
    });
  });

  // ── Successful render ──
  it("renders strategy name after loading", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      const matches = screen.getAllByText("Value Investing");
      expect(matches.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("renders the description", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Buy undervalued stocks")).toBeInTheDocument();
    });
  });

  it("renders the detailed description in strategy overview", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Detailed explanation of value investing strategy.")).toBeInTheDocument();
    });
  });

  it("renders the risk badge", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Moderate Risk")).toBeInTheDocument();
    });
  });

  it("renders key metrics section", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Key Metrics")).toBeInTheDocument();
      expect(screen.getByText("12.0%")).toBeInTheDocument(); // return
      expect(screen.getByText("15.0%")).toBeInTheDocument(); // volatility
      expect(screen.getByText("25.0%")).toBeInTheDocument(); // drawdown
      expect(screen.getByText("0.80")).toBeInTheDocument();  // sharpe
    });
  });

  it("displays category and sub-category", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      const matches = screen.getAllByText(/deep_value/);
      expect(matches.length).toBeGreaterThanOrEqual(1);
    });
    const categoryDd = screen.getAllByText(/^value$/i);
    expect(categoryDd.length).toBeGreaterThanOrEqual(1);
  });

  it("shows Beginner Friendly tag when suitable_for_beginners is true", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Beginner Friendly")).toBeInTheDocument();
    });
  });

  it("does not show Active Management tag when requires_active_management is false", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Value Investing");
    });
    expect(screen.queryByText("Active Management Required")).not.toBeInTheDocument();
  });

  it("shows author information", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Benjamin Graham")).toBeInTheDocument();
    });
  });

  it("shows source information", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText(/Source:/)).toBeInTheDocument();
    });
  });

  it("renders strategy parameters section", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Strategy Parameters")).toBeInTheDocument();
      expect(screen.getByText("quarterly")).toBeInTheDocument(); // rebalance
    });
  });

  it("renders minimum capital", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      const caps = screen.getAllByText(/\$5,000/);
      expect(caps.length).toBeGreaterThan(0);
    });
  });

  it("renders suitability section", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Suitability")).toBeInTheDocument();
      expect(screen.getByText("Suitable for beginners")).toBeInTheDocument();
    });
  });

  it("shows passive management text when not active", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Passive, low-maintenance approach")).toBeInTheDocument();
    });
  });

  it("shows best market condition", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText(/bear market/i)).toBeInTheDocument();
    });
  });

  // ── Navigation ──
  it("renders breadcrumb navigation", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Home")).toBeInTheDocument();
    });
    const homeLink = screen.getByText("Home").closest("a");
    expect(homeLink).toHaveAttribute("href", "/");
  });

  it("renders header with links to features, strategies, pricing", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Features")).toBeInTheDocument();
      expect(screen.getByText("Pricing")).toBeInTheDocument();
    });
  });

  it("renders CTA section", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Ready to Implement This Strategy?")).toBeInTheDocument();
      expect(screen.getByText("Start Free Trial")).toBeInTheDocument();
    });
  });

  it("renders login and register links", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Log in")).toBeInTheDocument();
      expect(screen.getByText("Get Started")).toBeInTheDocument();
    });
  });

  // ── Aligned Stocks ──
  it("renders aligned stocks section with data", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Aligned Stocks")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText("BRK.B")).toBeInTheDocument();
      expect(screen.getByText("Berkshire Hathaway")).toBeInTheDocument();
      expect(screen.getByText("92%")).toBeInTheDocument();
      expect(screen.getByText("strong")).toBeInTheDocument();
    });
  });

  it("shows no aligned stocks message when empty", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/aligned-stocks")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ aligned_stocks: [] }) });
      }
      if (url.includes("/books")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve(STRATEGY_DATA) });
    });
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("No Aligned Stocks Yet")).toBeInTheDocument();
    });
  });

  it("handles aligned stocks API failure gracefully", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/aligned-stocks")) {
        return Promise.reject(new Error("Server error"));
      }
      if (url.includes("/books")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve(STRATEGY_DATA) });
    });
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Value Investing");
    });
    // Should not crash - shows empty state
    await waitFor(() => {
      expect(screen.getByText("No Aligned Stocks Yet")).toBeInTheDocument();
    });
  });

  // ── Book Recommendations ──
  it("renders book recommendations when available", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Recommended Reading")).toBeInTheDocument();
      expect(screen.getByText("The Intelligent Investor")).toBeInTheDocument();
      expect(screen.getByText("Security Analysis")).toBeInTheDocument();
    });
  });

  it("renders book with cover image", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      const img = screen.getByAltText("Cover of The Intelligent Investor");
      expect(img).toHaveAttribute("src", "https://example.com/cover.jpg");
    });
  });

  it("renders book without cover image with placeholder icon", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      // Security Analysis has no cover_image_url
      expect(screen.getByText("Security Analysis")).toBeInTheDocument();
    });
  });

  it("renders View on Amazon link for books with URL", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      const amazonLink = screen.getByText("View on Amazon");
      expect(amazonLink.closest("a")).toHaveAttribute("href", "https://amazon.com/book1");
      expect(amazonLink.closest("a")).toHaveAttribute("target", "_blank");
    });
  });

  it("tracks book click when Amazon link is clicked", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("View on Amazon")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("View on Amazon"));
    await waitFor(() => {
      const clickCalls = mockFetch.mock.calls.filter(([url]: any) => url.includes("/click"));
      expect(clickCalls.length).toBe(1);
    });
  });

  it("does not render book section when no books", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/books")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      }
      if (url.includes("/aligned-stocks")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve(ALIGNED_STOCKS) });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve(STRATEGY_DATA) });
    });
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Value Investing");
    });
    expect(screen.queryByText("Recommended Reading")).not.toBeInTheDocument();
  });

  // ── BacktestWidget integration ──
  it("renders the BacktestWidget component", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByTestId("backtest-widget")).toBeInTheDocument();
      expect(screen.getByTestId("backtest-widget")).toHaveAttribute("data-strategy-id", "value-investing");
    });
  });

  // ── Disclaimer & Footer ──
  it("renders the investment disclaimer", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText("Investment Disclaimer")).toBeInTheDocument();
    });
  });

  it("renders the footer with copyright", async () => {
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText(/Strategy Investor. All rights reserved/)).toBeInTheDocument();
    });
  });

  // ── Risk levels (RiskBadge branch coverage) ──
  it("renders Low Risk badge", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/aligned-stocks")) return Promise.resolve({ ok: true, json: () => Promise.resolve({ aligned_stocks: [] }) });
      if (url.includes("/books")) return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ...STRATEGY_DATA, risk_level: "low" }) });
    });
    render(<StrategyDetailClient slug="low-risk" />);
    await waitFor(() => expect(screen.getByText("Low Risk")).toBeInTheDocument());
  });

  it("renders High Risk badge", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/aligned-stocks")) return Promise.resolve({ ok: true, json: () => Promise.resolve({ aligned_stocks: [] }) });
      if (url.includes("/books")) return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ...STRATEGY_DATA, risk_level: "high" }) });
    });
    render(<StrategyDetailClient slug="high-risk" />);
    await waitFor(() => expect(screen.getByText("High Risk")).toBeInTheDocument());
  });

  it("renders Very High Risk badge", async () => {
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/aligned-stocks")) return Promise.resolve({ ok: true, json: () => Promise.resolve({ aligned_stocks: [] }) });
      if (url.includes("/books")) return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ ...STRATEGY_DATA, risk_level: "very_high" }) });
    });
    render(<StrategyDetailClient slug="very-high" />);
    await waitFor(() => expect(screen.getByText("Very High Risk")).toBeInTheDocument());
  });

  // ── Nested API response normalization ──
  it("normalizes nested metrics from detail endpoint shape", async () => {
    const nestedResponse = {
      strategy_id: 2,
      name: "Nested Strategy",
      slug: "nested-strategy",
      category: "growth",
      description: "A nested shape strategy",
      risk_level: "high",
      time_horizon: "medium_term",
      best_market_condition: "bull_market",
      metrics: {
        expected_annual_return: 0.2,
        expected_volatility: 0.18,
        expected_sharpe_ratio: 1.1,
        expected_max_drawdown: 0.3,
      },
      constraints: { minimum_capital: 10000 },
      suitability: { suitable_for_beginners: false, requires_active_management: true },
      is_active: true,
    };
    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/aligned-stocks")) return Promise.resolve({ ok: true, json: () => Promise.resolve({ aligned_stocks: [] }) });
      if (url.includes("/books")) return Promise.resolve({ ok: true, json: () => Promise.resolve([]) });
      return Promise.resolve({ ok: true, json: () => Promise.resolve(nestedResponse) });
    });
    render(<StrategyDetailClient slug="nested-strategy" />);
    await waitFor(() => {
      expect(screen.getByText("20.0%")).toBeInTheDocument(); // return
      expect(screen.getByText("Active Management Required")).toBeInTheDocument();
      expect(screen.getByText("Recommended for experienced investors")).toBeInTheDocument();
    });
  });

  // ── Does not show slug-less content ──
  it("does not fetch when slug is empty", async () => {
    render(<StrategyDetailClient slug="" />);
    // Should stay in loading state since the useEffect doesn't run with empty slug
    const pulses = document.querySelectorAll(".shimmer");
    expect(pulses.length).toBeGreaterThan(0);
    // Verify no fetch was called for strategy detail
    expect(mockFetch).not.toHaveBeenCalled();
  });

  // ── Sign in CTA for unauthenticated users with aligned stocks ──
  it("shows sign-in link when unauthenticated and has aligned stocks", async () => {
    const { useAuthStore } = require("@/lib/api");
    useAuthStore.mockImplementation((selector?: any) => {
      const state = { isAuthenticated: false };
      return selector ? selector(state) : state;
    });
    setupFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);
    await waitFor(() => {
      expect(screen.getByText(/Sign in to see full analysis/)).toBeInTheDocument();
    });
  });
});
