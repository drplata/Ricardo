/**
 * Comprehensive tests for all API objects in api.ts.
 *
 * Strategy: mock the axios instance once, then test every API method
 * to verify the correct HTTP verb, URL, and data are sent.
 */

// ── Mock axios ──────────────────────────────────────────────────────────────
const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPatch = jest.fn();
const mockPut = jest.fn();
const mockDelete = jest.fn();

const mockAxiosInstance = {
  get: mockGet,
  post: mockPost,
  patch: mockPatch,
  put: mockPut,
  delete: mockDelete,
  interceptors: {
    request: { use: jest.fn() },
    response: { use: jest.fn() },
  },
  defaults: { headers: { common: {} } },
};

jest.mock("axios", () => ({
  __esModule: true,
  default: {
    create: jest.fn(() => mockAxiosInstance),
    post: jest.fn(),
  },
}));

jest.mock("zustand/middleware", () => ({
  persist: (fn: any) => fn,
}));

// ── Import all API objects ──────────────────────────────────────────────────
import {
  authApi,
  portfolioApi,
  userApi,
  marketApi,
  analysisApi,
  strategyApi,
  kpiApi,
  customStrategyApi,
  bookApi,
  optionsApi,
  cryptoApi,
  taxApi,
  reportsApi,
  tradingApi,
  billingApi,
  watchlistApi,
  adminApi,
  newsApi,
  brokerApi,
  analyticsApi,
  newsSignalApi,
  dataExportApi,
  alertsApi,
  apiKeysApi,
} from "@/lib/api";

// ── Helper ──────────────────────────────────────────────────────────────────
const mockResponse = (data: unknown = {}) => ({ data });

beforeEach(() => {
  jest.clearAllMocks();
  mockGet.mockResolvedValue(mockResponse());
  mockPost.mockResolvedValue(mockResponse());
  mockPatch.mockResolvedValue(mockResponse());
  mockPut.mockResolvedValue(mockResponse());
  mockDelete.mockResolvedValue(mockResponse());
});

// ═════════════════════════════════════════════════════════════════════════════
// AUTH API
// ═════════════════════════════════════════════════════════════════════════════
describe("authApi", () => {
  it("login sends FormData POST to /auth/login", async () => {
    await authApi.login("user@test.com", "pass123");
    expect(mockPost).toHaveBeenCalledWith(
      "/auth/login",
      expect.any(FormData),
      expect.objectContaining({ headers: expect.any(Object) }),
    );
  });

  it("login includes totp_code when provided", async () => {
    await authApi.login("user@test.com", "pass123", "123456");
    const formData = mockPost.mock.calls[0][1] as FormData;
    expect(formData.get("totp_code")).toBe("123456");
  });

  it("register posts to /auth/register", async () => {
    const data = {
      email: "a@b.com",
      password: "pw",
      username: "u",
      country_code: "US",
      jurisdiction: "US",
      accepted_terms: true,
    };
    await authApi.register(data);
    expect(mockPost).toHaveBeenCalledWith("/auth/register", data);
  });

  it("me gets /auth/me", async () => {
    await authApi.me();
    expect(mockGet).toHaveBeenCalledWith("/auth/me");
  });

  it("refresh posts refresh_token", async () => {
    await authApi.refresh("rt-123");
    expect(mockPost).toHaveBeenCalledWith("/auth/refresh", { refresh_token: "rt-123" });
  });

  it("forgotPassword posts email", async () => {
    await authApi.forgotPassword("a@b.com");
    expect(mockPost).toHaveBeenCalledWith("/auth/password/reset-request", { email: "a@b.com" });
  });

  it("resetPassword posts token and new_password", async () => {
    await authApi.resetPassword("tok", "newpw");
    expect(mockPost).toHaveBeenCalledWith("/auth/password/reset-confirm", { token: "tok", new_password: "newpw" });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// PORTFOLIO API
// ═════════════════════════════════════════════════════════════════════════════
describe("portfolioApi", () => {
  it("list gets /portfolios", async () => {
    await portfolioApi.list();
    expect(mockGet).toHaveBeenCalledWith("/portfolios");
  });

  it("get fetches by id", async () => {
    await portfolioApi.get("p1");
    expect(mockGet).toHaveBeenCalledWith("/portfolios/p1");
  });

  it("create posts data", async () => {
    const data = { name: "My Portfolio", capital: 10000 };
    await portfolioApi.create(data);
    expect(mockPost).toHaveBeenCalledWith("/portfolios", data);
  });

  it("update patches by id", async () => {
    await portfolioApi.update("p1", { name: "New Name" });
    expect(mockPatch).toHaveBeenCalledWith("/portfolios/p1", { name: "New Name" });
  });

  it("delete removes by id", async () => {
    await portfolioApi.delete("p1");
    expect(mockDelete).toHaveBeenCalledWith("/portfolios/p1");
  });

  it("positions gets portfolio positions", async () => {
    await portfolioApi.positions("p1");
    expect(mockGet).toHaveBeenCalledWith("/portfolios/p1/positions");
  });

  it("performance gets with default period", async () => {
    await portfolioApi.performance("p1");
    expect(mockGet).toHaveBeenCalledWith("/portfolios/p1/performance?period=1M");
  });

  it("performance gets with custom period", async () => {
    await portfolioApi.performance("p1", "6M");
    expect(mockGet).toHaveBeenCalledWith("/portfolios/p1/performance?period=6M");
  });

  it("exportPortfolio gets as blob", async () => {
    await portfolioApi.exportPortfolio("p1", "csv");
    expect(mockGet).toHaveBeenCalledWith("/portfolios/p1/export?format=csv", { responseType: "blob" });
  });

  it("analyze gets analysis", async () => {
    await portfolioApi.analyze("p1");
    expect(mockGet).toHaveBeenCalledWith("/portfolios/p1/analysis");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// USER API
// ═════════════════════════════════════════════════════════════════════════════
describe("userApi", () => {
  it("updateJurisdiction patches", async () => {
    const data = { jurisdiction: "US", country_code: "US" };
    await userApi.updateJurisdiction(data);
    expect(mockPatch).toHaveBeenCalledWith("/users/jurisdiction", data);
  });

  it("getJurisdictionFeatures gets", async () => {
    await userApi.getJurisdictionFeatures();
    expect(mockGet).toHaveBeenCalledWith("/users/jurisdiction/features");
  });

  it("updateProfile patches", async () => {
    await userApi.updateProfile({ display_name: "Rick" });
    expect(mockPatch).toHaveBeenCalledWith("/users/profile", { display_name: "Rick" });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// MARKET API
// ═════════════════════════════════════════════════════════════════════════════
describe("marketApi", () => {
  it("quote gets by symbol", async () => {
    await marketApi.quote("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/market/quote/AAPL");
  });

  it("quotes gets multiple symbols", async () => {
    await marketApi.quotes(["AAPL", "MSFT"]);
    expect(mockGet).toHaveBeenCalledWith("/market/quotes?symbols=AAPL,MSFT");
  });

  it("history gets with default period", async () => {
    await marketApi.history("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/market/history/AAPL?period=1Y");
  });

  it("search encodes query", async () => {
    await marketApi.search("test stock");
    expect(mockGet).toHaveBeenCalledWith("/market/search?q=test%20stock");
  });

  it("globalSearch calls the global search endpoint", async () => {
    await marketApi.globalSearch("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/search?q=AAPL");
  });

  it("marketOverview gets overview", async () => {
    await marketApi.marketOverview();
    expect(mockGet).toHaveBeenCalledWith("/market/overview");
  });

  it("news gets with default limit", async () => {
    await marketApi.news();
    expect(mockGet).toHaveBeenCalledWith("/market/news?limit=20");
  });

  it("stockNews gets for symbol", async () => {
    await marketApi.stockNews("AAPL", 5);
    expect(mockGet).toHaveBeenCalledWith("/market/news/AAPL?limit=5");
  });

  it("platformStats gets stats", async () => {
    await marketApi.platformStats();
    expect(mockGet).toHaveBeenCalledWith("/market/platform-stats");
  });

  it("spyChart fetches and transforms data", async () => {
    mockGet.mockResolvedValueOnce({
      data: {
        data: Array.from({ length: 25 }, (_, i) => ({
          date: `2024-01-${String(i + 1).padStart(2, "0")}`,
          close: 450 + i,
        })),
      },
    });
    const result = await marketApi.spyChart();
    expect(mockGet).toHaveBeenCalledWith("/market/stocks/SPY/chart?interval=3M");
    expect(result.data.length).toBe(25);
    // First 19 entries should not have ma20
    expect(result.data[0]!.ma20).toBeUndefined();
    // Entry at index 19 should have ma20
    expect(result.data[19]!.ma20).toBeDefined();
  });

  it("spyChart rethrows errors", async () => {
    mockGet.mockRejectedValueOnce(new Error("Network fail"));
    await expect(marketApi.spyChart()).rejects.toThrow("Network fail");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// ANALYSIS API
// ═════════════════════════════════════════════════════════════════════════════
describe("analysisApi", () => {
  it("fundamental posts with symbol", async () => {
    await analysisApi.fundamental("AAPL");
    expect(mockPost).toHaveBeenCalledWith("/analysis/fundamental", { symbol: "AAPL" });
  });

  it("fundamental posts with wacc", async () => {
    const wacc = { equity_weight: 0.7, debt_weight: 0.3 } as any;
    await analysisApi.fundamental("AAPL", wacc);
    expect(mockPost).toHaveBeenCalledWith("/analysis/fundamental", { symbol: "AAPL", wacc });
  });

  it("technical posts", async () => {
    await analysisApi.technical("TSLA");
    expect(mockPost).toHaveBeenCalledWith("/analysis/technical", { symbol: "TSLA" });
  });

  it("sentiment posts", async () => {
    await analysisApi.sentiment("GOOGL");
    expect(mockPost).toHaveBeenCalledWith("/analysis/sentiment", { symbol: "GOOGL" });
  });

  it("deep posts with timeout", async () => {
    await analysisApi.deep("AAPL", true);
    expect(mockPost).toHaveBeenCalledWith(
      "/analysis/deep",
      { symbol: "AAPL", force_refresh: true },
      { timeout: 90_000 },
    );
  });

  it("committee posts", async () => {
    await analysisApi.committee("AAPL", "buy", "context");
    expect(mockPost).toHaveBeenCalledWith(
      "/analysis/committee",
      { symbol: "AAPL", action: "buy", context: "context" },
      { timeout: 60_000 },
    );
  });

  it("explain posts", async () => {
    await analysisApi.explain("P/E ratio");
    expect(mockPost).toHaveBeenCalledWith("/analysis/explain", { concept: "P/E ratio", context: undefined, refresh: false });
  });

  it("popularConcepts gets", async () => {
    await analysisApi.popularConcepts(10);
    expect(mockGet).toHaveBeenCalledWith("/analysis/concepts/popular?limit=10");
  });

  it("full posts with timeout", async () => {
    await analysisApi.full("AAPL");
    expect(mockPost).toHaveBeenCalledWith("/analysis/full", { symbol: "AAPL" }, { timeout: 90_000 });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// STRATEGY API
// ═════════════════════════════════════════════════════════════════════════════
describe("strategyApi", () => {
  it("list gets all strategies", async () => {
    await strategyApi.list();
    expect(mockGet).toHaveBeenCalledWith("/strategies");
  });

  it("get fetches by id", async () => {
    await strategyApi.get("s1");
    expect(mockGet).toHaveBeenCalledWith("/strategies/s1");
  });

  it("recommendations posts params", async () => {
    const params = { principal: 10000, time_horizon: "5Y", risk_level: "moderate", investment_goal: "growth" };
    await strategyApi.recommendations(params);
    expect(mockPost).toHaveBeenCalledWith("/strategies/recommendations", params);
  });

  it("alignedStocks gets with defaults", async () => {
    await strategyApi.alignedStocks("value-investing");
    expect(mockGet).toHaveBeenCalledWith("/strategies/value-investing/aligned-stocks?limit=20&min_alignment=40");
  });

  it("backtest posts params", async () => {
    const params = { strategy_id: "s1", start_date: "2020-01-01", end_date: "2024-01-01" };
    await strategyApi.backtest(params);
    expect(mockPost).toHaveBeenCalledWith("/strategies/backtest", params, expect.any(Object));
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// KPI & CUSTOM STRATEGY API
// ═════════════════════════════════════════════════════════════════════════════
describe("kpiApi", () => {
  it("list gets kpis with optional params", async () => {
    await kpiApi.list("financial", "revenue");
    expect(mockGet).toHaveBeenCalledWith(expect.stringContaining("/kpis?"));
  });

  it("get fetches by id", async () => {
    await kpiApi.get(1);
    expect(mockGet).toHaveBeenCalledWith("/kpis/1");
  });
});

describe("customStrategyApi", () => {
  it("create posts data", async () => {
    const data = { name: "My Strategy", risk_level: 5, time_horizon: "5Y", investment_category: "growth", kpi_selections: [] };
    await customStrategyApi.create(data);
    expect(mockPost).toHaveBeenCalledWith("/strategies/custom", data);
  });

  it("list gets custom strategies", async () => {
    await customStrategyApi.list();
    expect(mockGet).toHaveBeenCalledWith("/strategies/custom");
  });

  it("get fetches by id", async () => {
    await customStrategyApi.get(1);
    expect(mockGet).toHaveBeenCalledWith("/strategies/custom/1");
  });

  it("update patches", async () => {
    await customStrategyApi.update(1, { name: "Updated" });
    expect(mockPatch).toHaveBeenCalledWith("/strategies/custom/1", { name: "Updated" });
  });

  it("delete removes", async () => {
    await customStrategyApi.delete(1);
    expect(mockDelete).toHaveBeenCalledWith("/strategies/custom/1");
  });

  it("togglePublish posts", async () => {
    await customStrategyApi.togglePublish(1);
    expect(mockPost).toHaveBeenCalledWith("/strategies/custom/1/publish");
  });

  it("community gets with params", async () => {
    await customStrategyApi.community("growth", "newest", 25);
    expect(mockGet).toHaveBeenCalledWith(expect.stringContaining("/strategies/community?"));
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// BOOK API
// ═════════════════════════════════════════════════════════════════════════════
describe("bookApi", () => {
  it("getForStrategy gets books", async () => {
    await bookApi.getForStrategy(1, "custom");
    expect(mockGet).toHaveBeenCalledWith("/strategies/1/books?strategy_type=custom");
  });

  it("trackClick posts", async () => {
    await bookApi.trackClick(1, 2);
    expect(mockPost).toHaveBeenCalledWith("/strategies/1/books/2/click");
  });

  it("add posts admin book", async () => {
    await bookApi.add(1, { title: "Book" }, "system");
    expect(mockPost).toHaveBeenCalledWith("/admin/strategies/1/books?strategy_type=system", { title: "Book" });
  });

  it("update patches admin book", async () => {
    await bookApi.update(1, 2, { title: "Updated" });
    expect(mockPatch).toHaveBeenCalledWith("/admin/strategies/1/books/2", { title: "Updated" });
  });

  it("remove deletes admin book", async () => {
    await bookApi.remove(1, 2);
    expect(mockDelete).toHaveBeenCalledWith("/admin/strategies/1/books/2");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// OPTIONS API
// ═════════════════════════════════════════════════════════════════════════════
describe("optionsApi", () => {
  it("price posts data", async () => {
    const data = { option_type: "call" as const, stock_price: 150, strike: 160, days_to_expiry: 30, volatility: 0.25 };
    await optionsApi.price(data);
    expect(mockPost).toHaveBeenCalledWith("/options/price", data);
  });

  it("impliedVolatility posts", async () => {
    const data = { option_type: "put" as const, market_price: 5, stock_price: 150, strike: 140, days_to_expiry: 30 };
    await optionsApi.impliedVolatility(data);
    expect(mockPost).toHaveBeenCalledWith("/options/implied-volatility", data);
  });

  it("buildStrategy posts", async () => {
    const data = { strategy_type: "iron_condor", underlying_symbol: "SPY", underlying_price: 450, volatility: 0.2, expiration_days: 45 };
    await optionsApi.buildStrategy(data);
    expect(mockPost).toHaveBeenCalledWith("/options/strategy/build", data);
  });

  it("analyzeStrategy posts", async () => {
    const data = { strategy_type: "straddle", underlying_symbol: "AAPL", underlying_price: 170, volatility: 0.3, expiration_days: 30 };
    await optionsApi.analyzeStrategy(data);
    expect(mockPost).toHaveBeenCalledWith("/options/strategy/analyze", data);
  });

  it("recommendations gets", async () => {
    await optionsApi.recommendations("bullish", "moderate", 150);
    expect(mockGet).toHaveBeenCalledWith(
      "/options/strategy/recommendations?outlook=bullish&risk_tolerance=moderate&stock_price=150",
    );
  });

  it("strategies lists all", async () => {
    await optionsApi.strategies();
    expect(mockGet).toHaveBeenCalledWith("/options/strategies/list");
  });

  it("greeksExplain gets", async () => {
    await optionsApi.greeksExplain();
    expect(mockGet).toHaveBeenCalledWith("/options/greeks/explain");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// CRYPTO API
// ═════════════════════════════════════════════════════════════════════════════
describe("cryptoApi", () => {
  it("asset gets by symbol", async () => {
    await cryptoApi.asset("BTC");
    expect(mockGet).toHaveBeenCalledWith("/crypto/asset/BTC");
  });

  it("assets gets multiple", async () => {
    await cryptoApi.assets(["BTC", "ETH"]);
    expect(mockGet).toHaveBeenCalledWith("/crypto/assets?symbols=BTC,ETH");
  });

  it("top gets with defaults", async () => {
    await cryptoApi.top();
    expect(mockGet).toHaveBeenCalledWith(expect.stringContaining("/crypto/top?"));
  });

  it("marketOverview gets", async () => {
    await cryptoApi.marketOverview();
    expect(mockGet).toHaveBeenCalledWith("/crypto/market-overview");
  });

  it("onChain gets", async () => {
    await cryptoApi.onChain("ETH");
    expect(mockGet).toHaveBeenCalledWith("/crypto/on-chain/ETH");
  });

  it("recommendations gets", async () => {
    await cryptoApi.recommendations("aggressive", 50000);
    expect(mockGet).toHaveBeenCalledWith(
      "/crypto/recommendations?risk_tolerance=aggressive&investment_amount=50000",
    );
  });

  it("categories gets", async () => {
    await cryptoApi.categories();
    expect(mockGet).toHaveBeenCalledWith("/crypto/categories");
  });

  it("education gets", async () => {
    await cryptoApi.education();
    expect(mockGet).toHaveBeenCalledWith("/crypto/education");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// TAX API
// ═════════════════════════════════════════════════════════════════════════════
describe("taxApi", () => {
  it("opportunities posts tax lots", async () => {
    const data = { tax_lots: [{ lot_id: "1", symbol: "AAPL", shares: 10, cost_basis: 150, purchase_date: "2023-01-01", current_price: 140 }] };
    await taxApi.opportunities(data);
    expect(mockPost).toHaveBeenCalledWith("/tax-harvesting/opportunities", data);
  });

  it("recordHarvest posts", async () => {
    const data = { symbol: "AAPL", shares_sold: 10, loss_amount: 100 };
    await taxApi.recordHarvest(data);
    expect(mockPost).toHaveBeenCalledWith("/tax-harvesting/record-harvest", data);
  });

  it("checkWashSale posts", async () => {
    await taxApi.checkWashSale("AAPL", "2024-01-01");
    expect(mockPost).toHaveBeenCalledWith("/tax-harvesting/check-wash-sale", { symbol: "AAPL", purchase_date: "2024-01-01" });
  });

  it("calendar gets", async () => {
    await taxApi.calendar();
    expect(mockGet).toHaveBeenCalledWith("/tax-harvesting/wash-sale-calendar?days_back=60&days_forward=60");
  });

  it("yearEndStrategy posts", async () => {
    const data = { tax_lots: [], realized_gains: 5000 };
    await taxApi.yearEndStrategy(data);
    expect(mockPost).toHaveBeenCalledWith("/tax-harvesting/year-end-strategy", data);
  });

  it("replacements gets", async () => {
    await taxApi.replacements("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/tax-harvesting/replacement-securities/AAPL");
  });

  it("rules gets", async () => {
    await taxApi.rules();
    expect(mockGet).toHaveBeenCalledWith("/tax-harvesting/rules");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// REPORTS API
// ═════════════════════════════════════════════════════════════════════════════
describe("reportsApi", () => {
  it("generate posts", async () => {
    await reportsApi.generate("performance", "p1", "pdf");
    expect(mockPost).toHaveBeenCalledWith("/reports", { report_type: "performance", portfolio_id: "p1", format: "pdf" });
  });

  it("list gets", async () => {
    await reportsApi.list();
    expect(mockGet).toHaveBeenCalledWith("/reports");
  });

  it("types gets", async () => {
    await reportsApi.types();
    expect(mockGet).toHaveBeenCalledWith("/reports/types");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// TRADING API
// ═════════════════════════════════════════════════════════════════════════════
describe("tradingApi", () => {
  it("createOrder posts", async () => {
    const data = { symbol: "AAPL", side: "buy", quantity: 10 };
    await tradingApi.createOrder(data);
    expect(mockPost).toHaveBeenCalledWith("/trading/orders", data);
  });

  it("listOrders gets with params", async () => {
    await tradingApi.listOrders({ status_filter: "filled" });
    expect(mockGet).toHaveBeenCalledWith("/trading/orders", { params: { status_filter: "filled" } });
  });

  it("getOrder gets by id", async () => {
    await tradingApi.getOrder("o1");
    expect(mockGet).toHaveBeenCalledWith("/trading/orders/o1");
  });

  it("cancelOrder deletes", async () => {
    await tradingApi.cancelOrder("o1");
    expect(mockDelete).toHaveBeenCalledWith("/trading/orders/o1");
  });

  it("account gets", async () => {
    await tradingApi.account();
    expect(mockGet).toHaveBeenCalledWith("/trading/account");
  });

  it("positions gets", async () => {
    await tradingApi.positions();
    expect(mockGet).toHaveBeenCalledWith("/trading/positions");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// BILLING API
// ═════════════════════════════════════════════════════════════════════════════
describe("billingApi", () => {
  it("getSubscription gets", async () => {
    await billingApi.getSubscription();
    expect(mockGet).toHaveBeenCalledWith("/billing/subscription");
  });

  it("getTiers gets", async () => {
    await billingApi.getTiers();
    expect(mockGet).toHaveBeenCalledWith("/billing/tiers");
  });

  it("getCredits gets", async () => {
    await billingApi.getCredits();
    expect(mockGet).toHaveBeenCalledWith("/billing/credits");
  });

  it("getCreditCosts gets", async () => {
    await billingApi.getCreditCosts();
    expect(mockGet).toHaveBeenCalledWith("/billing/credits/costs");
  });

  it("getUsage gets with params", async () => {
    await billingApi.getUsage(7);
    expect(mockGet).toHaveBeenCalledWith("/billing/usage", { params: { days: 7 } });
  });

  it("getInvoices gets with limit", async () => {
    await billingApi.getInvoices(5);
    expect(mockGet).toHaveBeenCalledWith("/billing/invoices", { params: { limit: 5 } });
  });

  it("purchaseCredits posts", async () => {
    await billingApi.purchaseCredits(100);
    expect(mockPost).toHaveBeenCalledWith("/billing/credits/purchase", { amount: 100 });
  });

  it("cancelSubscription posts", async () => {
    await billingApi.cancelSubscription(true);
    expect(mockPost).toHaveBeenCalledWith("/billing/subscription/cancel", null, { params: { immediate: true } });
  });

  it("createSubscription posts", async () => {
    await billingApi.createSubscription("pro");
    expect(mockPost).toHaveBeenCalledWith("/billing/subscription", { tier_id: "pro" });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// WATCHLIST API
// ═════════════════════════════════════════════════════════════════════════════
describe("watchlistApi", () => {
  it("list gets", async () => {
    await watchlistApi.list();
    expect(mockGet).toHaveBeenCalledWith("/notifications/watchlist");
  });

  it("add posts", async () => {
    const params = { symbol: "AAPL", notes: "Watch this" };
    await watchlistApi.add(params);
    expect(mockPost).toHaveBeenCalledWith("/notifications/watchlist", params);
  });

  it("get fetches by symbol", async () => {
    await watchlistApi.get("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/notifications/watchlist/AAPL");
  });

  it("update patches", async () => {
    await watchlistApi.update("AAPL", { notes: "updated" });
    expect(mockPatch).toHaveBeenCalledWith("/notifications/watchlist/AAPL", { notes: "updated" });
  });

  it("remove deletes", async () => {
    await watchlistApi.remove("AAPL");
    expect(mockDelete).toHaveBeenCalledWith("/notifications/watchlist/AAPL");
  });

  it("check gets", async () => {
    await watchlistApi.check("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/notifications/watchlist/AAPL/check");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// ADMIN API (sampling key methods)
// ═════════════════════════════════════════════════════════════════════════════
describe("adminApi", () => {
  it("listUsers gets with params", async () => {
    await adminApi.listUsers(1, 50, "test");
    expect(mockGet).toHaveBeenCalledWith("/admin/users", { params: { page: 1, page_size: 50, search: "test" } });
  });

  it("getUser gets by id", async () => {
    await adminApi.getUser("u1");
    expect(mockGet).toHaveBeenCalledWith("/admin/users/u1");
  });

  it("updateUser patches", async () => {
    await adminApi.updateUser("u1", { role: "admin" });
    expect(mockPatch).toHaveBeenCalledWith("/admin/users/u1", { role: "admin" });
  });

  it("systemStats gets", async () => {
    await adminApi.systemStats();
    expect(mockGet).toHaveBeenCalledWith("/admin/system/stats");
  });

  it("systemHealth gets", async () => {
    await adminApi.systemHealth();
    expect(mockGet).toHaveBeenCalledWith("/admin/system/health");
  });

  it("aiUsage gets", async () => {
    await adminApi.aiUsage(14);
    expect(mockGet).toHaveBeenCalledWith("/admin/ai/usage", { params: { days: 14 } });
  });

  it("aiProviders gets", async () => {
    await adminApi.aiProviders();
    expect(mockGet).toHaveBeenCalledWith("/admin/ai/providers");
  });

  it("aiResetCircuit posts", async () => {
    await adminApi.aiResetCircuit("openai");
    expect(mockPost).toHaveBeenCalledWith("/admin/ai/providers/openai/reset-circuit");
  });

  it("aiProviderConfig gets", async () => {
    await adminApi.aiProviderConfig();
    expect(mockGet).toHaveBeenCalledWith("/admin/ai/provider-config");
  });

  it("updateAiProviderConfig patches", async () => {
    const data = { primary_provider: "openai" };
    await adminApi.updateAiProviderConfig(data);
    expect(mockPatch).toHaveBeenCalledWith("/admin/ai/provider-config", data);
  });

  it("aiHealthLogs gets", async () => {
    await adminApi.aiHealthLogs(48, "anthropic");
    expect(mockGet).toHaveBeenCalledWith("/admin/ai/health-logs", { params: { hours: 48, provider: "anthropic" } });
  });

  it("dataProviderStatus gets", async () => {
    await adminApi.dataProviderStatus();
    expect(mockGet).toHaveBeenCalledWith("/admin/data-providers/status");
  });

  it("resetDataProviderCircuit posts", async () => {
    await adminApi.resetDataProviderCircuit("polygon");
    expect(mockPost).toHaveBeenCalledWith("/admin/data-providers/polygon/reset-circuit");
  });

  it("revenue gets", async () => {
    await adminApi.revenue(7);
    expect(mockGet).toHaveBeenCalledWith("/admin/billing/revenue", { params: { days: 7 } });
  });

  it("grantCredits posts", async () => {
    await adminApi.grantCredits("u1", 100, "bonus");
    expect(mockPost).toHaveBeenCalledWith("/admin/billing/grant-credits", { user_id: "u1", amount: 100, reason: "bonus" });
  });

  it("auditLogs gets", async () => {
    await adminApi.auditLogs(2, "security");
    expect(mockGet).toHaveBeenCalledWith("/admin/audit/logs", { params: { page: 2, category: "security" } });
  });

  it("createAlert posts", async () => {
    await adminApi.createAlert({ title: "Alert", message: "Test", severity: "high" });
    expect(mockPost).toHaveBeenCalledWith("/admin/alerts", { title: "Alert", message: "Test", severity: "high" });
  });

  it("listAlerts gets", async () => {
    await adminApi.listAlerts(false);
    expect(mockGet).toHaveBeenCalledWith("/admin/alerts", { params: { active_only: false } });
  });

  it("dismissAlert patches", async () => {
    await adminApi.dismissAlert(1);
    expect(mockPatch).toHaveBeenCalledWith("/admin/alerts/1");
  });

  it("featureFlags gets", async () => {
    await adminApi.featureFlags();
    expect(mockGet).toHaveBeenCalledWith("/admin/feature-flags");
  });

  it("setFeatureFlag patches", async () => {
    await adminApi.setFeatureFlag("dark_mode", "true");
    expect(mockPatch).toHaveBeenCalledWith("/admin/feature-flags/dark_mode", { value: "true" });
  });

  it("createBanner posts", async () => {
    await adminApi.createBanner({ message: "Maintenance", banner_type: "warning" });
    expect(mockPost).toHaveBeenCalledWith("/admin/banners", { message: "Maintenance", banner_type: "warning" });
  });

  it("listBanners gets", async () => {
    await adminApi.listBanners();
    expect(mockGet).toHaveBeenCalledWith("/admin/banners", { params: { active_only: true } });
  });

  it("toggleBanner patches", async () => {
    await adminApi.toggleBanner(1);
    expect(mockPatch).toHaveBeenCalledWith("/admin/banners/1");
  });

  it("webhookStatus gets", async () => {
    await adminApi.webhookStatus();
    expect(mockGet).toHaveBeenCalledWith("/admin/integrations/webhooks");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// NEWS API
// ═════════════════════════════════════════════════════════════════════════════
describe("newsApi", () => {
  it("market gets news", async () => {
    await newsApi.market(10);
    expect(mockGet).toHaveBeenCalledWith("/market/news", { params: { limit: 10 } });
  });

  it("stock gets by symbol", async () => {
    await newsApi.stock("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/market/news/AAPL");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// BROKER API (sampling key methods)
// ═════════════════════════════════════════════════════════════════════════════
describe("brokerApi", () => {
  it("connect posts", async () => {
    await brokerApi.connect("snaptrade", "alpaca");
    expect(mockPost).toHaveBeenCalledWith("/broker/connect", { provider: "snaptrade", brokerage_name: "alpaca" }, { timeout: 45_000 });
  });

  it("confirmCallback posts", async () => {
    await brokerApi.confirmCallback("auth-123");
    expect(mockPost).toHaveBeenCalledWith("/broker/callback-confirm", { authorization_id: "auth-123" });
  });

  it("connections gets", async () => {
    await brokerApi.connections();
    expect(mockGet).toHaveBeenCalledWith("/broker/connections");
  });

  it("disconnect deletes", async () => {
    await brokerApi.disconnect(1);
    expect(mockDelete).toHaveBeenCalledWith("/broker/connections/1");
  });

  it("account gets", async () => {
    await brokerApi.account();
    expect(mockGet).toHaveBeenCalledWith("/broker/account");
  });

  it("positions gets", async () => {
    await brokerApi.positions();
    expect(mockGet).toHaveBeenCalledWith("/broker/positions");
  });

  it("placeOrder posts", async () => {
    const order = { symbol: "AAPL", side: "buy" as const, quantity: 5 };
    await brokerApi.placeOrder(order);
    expect(mockPost).toHaveBeenCalledWith("/broker/orders", order);
  });

  it("orderImpact posts", async () => {
    const order = { symbol: "AAPL", side: "buy", quantity: 5 };
    await brokerApi.orderImpact(order);
    expect(mockPost).toHaveBeenCalledWith("/broker/orders/impact", order);
  });

  it("executeChecked posts", async () => {
    const data = { trade_id: "t1", symbol: "AAPL", side: "buy", quantity: 5 };
    await brokerApi.executeChecked(data);
    expect(mockPost).toHaveBeenCalledWith("/broker/orders/execute", data);
  });

  it("orders gets with limit", async () => {
    await brokerApi.orders(25);
    expect(mockGet).toHaveBeenCalledWith("/broker/orders", { params: { limit: 25 } });
  });

  it("cancelOrder deletes", async () => {
    await brokerApi.cancelOrder("o1");
    expect(mockDelete).toHaveBeenCalledWith("/broker/orders/o1");
  });

  it("resetPaper posts", async () => {
    await brokerApi.resetPaper();
    expect(mockPost).toHaveBeenCalledWith("/broker/paper/reset");
  });

  it("health gets", async () => {
    await brokerApi.health();
    expect(mockGet).toHaveBeenCalledWith("/broker/health");
  });

  it("providers gets", async () => {
    await brokerApi.providers();
    expect(mockGet).toHaveBeenCalledWith("/broker/providers");
  });

  it("syncPositions posts", async () => {
    await brokerApi.syncPositions(1);
    expect(mockPost).toHaveBeenCalledWith("/broker/sync/1");
  });

  it("syncedPositions gets", async () => {
    await brokerApi.syncedPositions(1);
    expect(mockGet).toHaveBeenCalledWith("/broker/synced-positions", { params: { connection_id: 1 } });
  });

  it("trackPosition patches", async () => {
    await brokerApi.trackPosition(1, 2, 3);
    expect(mockPatch).toHaveBeenCalledWith("/broker/synced-positions/1/track", null, { params: { portfolio_id: 2, strategy_id: 3 } });
  });

  it("rebalancePrefs gets", async () => {
    await brokerApi.rebalancePrefs(1);
    expect(mockGet).toHaveBeenCalledWith("/broker/rebalance-prefs/1");
  });

  it("setRebalancePrefs patches", async () => {
    const prefs = { mode: "manual" };
    await brokerApi.setRebalancePrefs(1, prefs);
    expect(mockPatch).toHaveBeenCalledWith("/broker/rebalance-prefs/1", prefs);
  });

  it("rebalanceAnalysis gets", async () => {
    await brokerApi.rebalanceAnalysis(1);
    expect(mockGet).toHaveBeenCalledWith("/broker/rebalance-analysis/1");
  });

  it("rebalanceHistory gets", async () => {
    await brokerApi.rebalanceHistory(1, 25);
    expect(mockGet).toHaveBeenCalledWith("/broker/rebalance-history/1", { params: { limit: 25 } });
  });

  it("rebalanceExecute posts", async () => {
    await brokerApi.rebalanceExecute(1);
    expect(mockPost).toHaveBeenCalledWith("/broker/rebalance-execute/1");
  });

  it("rebalanceApprove posts", async () => {
    await brokerApi.rebalanceApprove(1);
    expect(mockPost).toHaveBeenCalledWith("/broker/rebalance-approve/1");
  });

  it("rebalanceReject posts", async () => {
    await brokerApi.rebalanceReject(1);
    expect(mockPost).toHaveBeenCalledWith("/broker/rebalance-reject/1");
  });

  it("batchOrders posts", async () => {
    const orders = [{ symbol: "AAPL", side: "buy" as const, quantity: 5 }];
    await brokerApi.batchOrders(1, orders);
    expect(mockPost).toHaveBeenCalledWith("/broker/orders/batch", { portfolio_id: 1, orders });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// ANALYTICS API
// ═════════════════════════════════════════════════════════════════════════════
describe("analyticsApi", () => {
  it("ohlcv gets", async () => {
    await analyticsApi.ohlcv("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/analytics/ohlcv/AAPL", { params: { timeframe: "1D", limit: 500 } });
  });

  it("indicators gets", async () => {
    await analyticsApi.indicators("AAPL", "sma,rsi");
    expect(mockGet).toHaveBeenCalledWith("/analytics/indicators/AAPL", {
      params: { indicators: "sma,rsi", timeframe: "1D", params: undefined },
    });
  });

  it("supportResistance posts", async () => {
    await analyticsApi.supportResistance("AAPL");
    expect(mockPost).toHaveBeenCalledWith("/analytics/support-resistance", { ticker: "AAPL", period: "3M", method: "pivot_cluster" });
  });

  it("chartState gets", async () => {
    await analyticsApi.chartState("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/analytics/chart-state/AAPL");
  });

  it("saveChartState puts", async () => {
    await analyticsApi.saveChartState("AAPL", { zoom: 2 });
    expect(mockPut).toHaveBeenCalledWith("/analytics/chart-state/AAPL", { zoom: 2 });
  });

  it("compare gets", async () => {
    await analyticsApi.compare(["AAPL", "MSFT"]);
    expect(mockGet).toHaveBeenCalledWith("/analytics/compare", {
      params: { tickers: "AAPL,MSFT", timeframe: "1D", limit: 250 },
    });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// NEWS SIGNAL API
// ═════════════════════════════════════════════════════════════════════════════
describe("newsSignalApi", () => {
  it("getNews gets", async () => {
    await newsSignalApi.getNews("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/news/AAPL", { params: { limit: 20 } });
  });

  it("generateSignal posts", async () => {
    await newsSignalApi.generateSignal("AAPL");
    expect(mockPost).toHaveBeenCalledWith("/news/AAPL/signal");
  });

  it("getCachedSignal gets", async () => {
    await newsSignalApi.getCachedSignal("AAPL");
    expect(mockGet).toHaveBeenCalledWith("/news/AAPL/signal");
  });

  it("compareWithSentiment posts", async () => {
    await newsSignalApi.compareWithSentiment("AAPL", 0.75);
    expect(mockPost).toHaveBeenCalledWith("/news/AAPL/compare", { sentiment_score: 0.75 });
  });

  it("createAlert posts", async () => {
    await newsSignalApi.createAlert("AAPL");
    expect(mockPost).toHaveBeenCalledWith("/news/alerts", { ticker: "AAPL", alert_type: "strong_signal" });
  });

  it("listAlerts gets", async () => {
    await newsSignalApi.listAlerts();
    expect(mockGet).toHaveBeenCalledWith("/news/alerts");
  });

  it("removeAlert deletes", async () => {
    await newsSignalApi.removeAlert(1);
    expect(mockDelete).toHaveBeenCalledWith("/news/alerts/1");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// DATA EXPORT API
// ═════════════════════════════════════════════════════════════════════════════
describe("dataExportApi", () => {
  it("createExport posts", async () => {
    await dataExportApi.createExport("csv", "portfolios");
    expect(mockPost).toHaveBeenCalledWith("/data/export", { format: "csv", scope: "portfolios" });
  });

  it("getExportStatus gets", async () => {
    await dataExportApi.getExportStatus("job-1");
    expect(mockGet).toHaveBeenCalledWith("/data/export/job-1");
  });

  it("downloadExport gets as blob", async () => {
    await dataExportApi.downloadExport("job-1");
    expect(mockGet).toHaveBeenCalledWith("/data/export/job-1/download", { responseType: "blob" });
  });

  it("listExports gets", async () => {
    await dataExportApi.listExports();
    expect(mockGet).toHaveBeenCalledWith("/data/export");
  });

  it("requestGdprExport posts", async () => {
    await dataExportApi.requestGdprExport();
    expect(mockPost).toHaveBeenCalledWith("/data/gdpr/request-data");
  });

  it("requestAccountDeletion deletes", async () => {
    await dataExportApi.requestAccountDeletion(true);
    expect(mockDelete).toHaveBeenCalledWith("/data/gdpr/delete-account?confirm=true");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// ALERTS / NOTIFICATIONS API
// ═════════════════════════════════════════════════════════════════════════════
describe("alertsApi", () => {
  it("list gets with filters", async () => {
    await alertsApi.list("active", "price");
    expect(mockGet).toHaveBeenCalledWith("/alerts/", { params: { status: "active", alert_type: "price" } });
  });

  it("create posts", async () => {
    const data = { alert_type: "price", ticker: "AAPL", threshold: 200 };
    await alertsApi.create(data);
    expect(mockPost).toHaveBeenCalledWith("/alerts/", data);
  });

  it("get fetches by id", async () => {
    await alertsApi.get(1);
    expect(mockGet).toHaveBeenCalledWith("/alerts/1");
  });

  it("update patches", async () => {
    await alertsApi.update(1, { threshold: 250 });
    expect(mockPatch).toHaveBeenCalledWith("/alerts/1", { threshold: 250 });
  });

  it("delete removes", async () => {
    await alertsApi.delete(1);
    expect(mockDelete).toHaveBeenCalledWith("/alerts/1");
  });

  it("acknowledge posts", async () => {
    await alertsApi.acknowledge(1);
    expect(mockPost).toHaveBeenCalledWith("/alerts/1/acknowledge");
  });

  it("dismiss posts", async () => {
    await alertsApi.dismiss(1);
    expect(mockPost).toHaveBeenCalledWith("/alerts/1/dismiss");
  });

  it("listNotifications gets", async () => {
    await alertsApi.listNotifications(true);
    expect(mockGet).toHaveBeenCalledWith("/notifications", { params: { unread_only: true } });
  });

  it("getUnreadCount gets", async () => {
    await alertsApi.getUnreadCount();
    expect(mockGet).toHaveBeenCalledWith("/notifications/unread-count");
  });

  it("markRead posts", async () => {
    await alertsApi.markRead(1);
    expect(mockPost).toHaveBeenCalledWith("/notifications/1/read");
  });

  it("markAllRead posts", async () => {
    await alertsApi.markAllRead();
    expect(mockPost).toHaveBeenCalledWith("/notifications/read-all");
  });

  it("deleteNotification deletes", async () => {
    await alertsApi.deleteNotification(1);
    expect(mockDelete).toHaveBeenCalledWith("/notifications/1");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// API KEYS API
// ═════════════════════════════════════════════════════════════════════════════
describe("apiKeysApi", () => {
  it("create posts", async () => {
    const data = { name: "My Key", scopes: ["read:portfolio"] };
    await apiKeysApi.create(data);
    expect(mockPost).toHaveBeenCalledWith("/api-keys", data);
  });

  it("list gets", async () => {
    await apiKeysApi.list(false);
    expect(mockGet).toHaveBeenCalledWith("/api-keys", { params: { active_only: false } });
  });

  it("listScopes gets", async () => {
    await apiKeysApi.listScopes();
    expect(mockGet).toHaveBeenCalledWith("/api-keys/scopes");
  });

  it("get fetches by id", async () => {
    await apiKeysApi.get("k1");
    expect(mockGet).toHaveBeenCalledWith("/api-keys/k1");
  });

  it("updateScopes patches", async () => {
    await apiKeysApi.updateScopes("k1", ["read:all"]);
    expect(mockPatch).toHaveBeenCalledWith("/api-keys/k1/scopes", { scopes: ["read:all"] });
  });

  it("rotate posts", async () => {
    await apiKeysApi.rotate("k1");
    expect(mockPost).toHaveBeenCalledWith("/api-keys/k1/rotate");
  });

  it("revoke posts", async () => {
    await apiKeysApi.revoke("k1");
    expect(mockPost).toHaveBeenCalledWith("/api-keys/k1/revoke");
  });

  it("delete removes", async () => {
    await apiKeysApi.delete("k1");
    expect(mockDelete).toHaveBeenCalledWith("/api-keys/k1");
  });
});
