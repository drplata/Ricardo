import axios from "axios";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type {
  TokenResponse,
  UserProfile,
  MessageResponse,
  PortfolioResponse,
  PositionsResponse,
  PerformanceResponse,
  PortfolioAnalysisResponse,
  JurisdictionUpdate,
  JurisdictionFeatures,
  MarketOverviewResponse,
  MarketNewsResponse,
  StockNewsResponse,
  StockHistoryResponse,
  SearchResponse,
  TickerSearchResponse,
  QuoteResponse,
  PlatformStatsResponse,
  SpyChartDataPoint,
  FundamentalAnalysisResponse,
  TechnicalAnalysisResponse,
  SentimentAnalysisResponse,
  DeepAnalysisResponse,
  CommitteeResponse,
  FullAnalysisResponse,
  ExplainResponse,
  PopularConceptsResponse,
  StrategyResponse,
  StrategyRecommendationsResponse,
  AlignedStocksResponse,
  BacktestResponse,
  KPIResponse,
  CustomStrategyResponse,
  StrategyRating,
  LeaderboardEntry,
  CreatorProfile,
  StrategyPerformance,
  DRIPConfig,
  DividendEventResponse,
  RecurringInvestmentResponse,
  ESGScore,
  ESGBatchResponse,
  ESGScreenResponse,
  OptionPriceResponse,
  ImpliedVolatilityResponse,
  OptionStrategyResponse,
  OptionStrategyAnalysis,
  OptionRecommendation,
  OptionStrategyInfo,
  GreeksExplainResponse,
  CryptoAsset,
  CryptoMarketOverview,
  CryptoOnChainResponse,
  CryptoRecommendation,
  CryptoRecommendationsResponse,
  CryptoCategory,
  CryptoEducationContent,
  TaxOpportunity,
  TaxHarvestRecord,
  WashSaleCheckResponse,
  WashSaleCalendarResponse,
  YearEndStrategyResponse,
  ReplacementSecurityResponse,
  TaxRuleResponse,
  ReportResult,
  ReportSummary,
  ReportType,
  ExecutedOrderResponse,
  OrderDetailResponse,
  CancelOrderResponse,
  TradingAccountResponse,
  TradingPositionsResponse,
  PaperPositionsResponse,
  SubscriptionResponse,
  BillingTiersResponse,
  CreditsResponse,
  CreditCostsResponse,
  UsageResponse,
  InvoicesResponse,
  CreditPurchaseResponse,
  SubscriptionActionResponse,
  WatchlistItem,
  WatchlistListResponse,
  WatchlistCheckResponse,
  AdminUserResponse,
  SystemStatsResponse,
  SystemHealthResponse,
  AIProviderResponse,
  AIProviderConfig,
  AIHealthLog,
  AIUsageResponse,
  DataProviderStatus,
  AdminAlert,
  FeatureFlag,
  Banner,
  WebhookStatus,
  AuditLog,
  BrokerConnectResponse,
  BrokerConnection,
  BrokerAccountResponse,
  BrokerPosition,
  OrderImpactResponse,
  BrokerOrderResponse,
  BrokerHealthResponse,
  BrokerProvider,
  SyncResult,
  SyncedPosition,
  RebalancePrefsResponse,
  RebalanceAnalysisResponse,
  RebalanceHistoryEntry,
  OHLCVResponse,
  IndicatorsResponse,
  SupportResistanceResponse,
  ChartStateResponse,
  CompareResponse,
  NewsArticle,
  NewsSignal,
  NewsAlert,
  ExportJob,
  UserAlert,
  Notification,
  UnreadCountResponse,
  ApiKeyCreateResponse,
  ApiKeyInfo,
  ApiScope,
  PaginatedResponse,
  CostSummaryResponse,
  CostDailyResponse,
  CostByProviderResponse,
  CostVsRevenueResponse,
  SignalDistributionList,
  SignalDistributionMember,
  SignalDeliveryStatus,
  ContentFeaturesResponse,
  ContentFAQResponse,
  ContentLearnResponse,
  ContentDocsResponse,
  ContentCreditPackagesResponse,
  ContentPricingFeaturesResponse,
  SDLCAgentsResponse,
  SDLCTaskRunSummary,
  SDLCTaskRunDetail,
  SDLCProcessingResponse,
  SDLCAgentRunHistoryItem,
  AuditFinding,
  AuditReportSummary,
  AuditReportFull,
  RiskPreviewResponse,
  ComplianceFeaturesResponse,
  ComplianceDisclaimersResponse,
  LocaleListResponse,
  TranslationsResponse,
  TranslationCoverageResponse,
  TranslationUpdateResponse,
  RiskQuestion,
  RiskAssessmentResponse,
  PortfolioComparisonResponse,
  RoboAdvisorAnalyseResponse,
  RoboAdvisorStatusResponse,
  RoboAdvisorHistoryResponse,
  RoboAdvisorPreferencesUpdate,
  RoboAdvisorProfile,
  AIAvailableModels,
  CompanyDescriptionResponse,
  UnifiedPosition,
  UnifiedPositionsResponse,
  BundlePositionsRequest,
  BundlePositionsResponse,
  PositionUpdateRequest,
  PortfolioAnalyticsResponse,
  GuidedPortfolioPayload,
  GuidedPortfolioResponse,
  RLModel,
  RLModelCreateRequest,
  RLModelCreateResponse,
  RLModelStatusResponse,
  RLPredictResponse,
  RLDeployResponse,
  PreviewBacktestRequest,
  PreviewBacktestResponse,
  ForkStrategyResponse,
  InternationalMacroResponse,
  MacroRegimeResponse,
  MacroRateCurrentResponse,
} from "../types/api";

// =============================================================================
// API CLIENT
// =============================================================================

const API_URL = process.env.NEXT_PUBLIC_API_URL || "https://api.strategy-investor.com";

export const api = axios.create({
  baseURL: `${API_URL}/api/v1`,
  timeout: 30_000, // 30 s — general API timeout (AI endpoints override below)
  headers: {
    "Content-Type": "application/json",
  },
});

// Add auth token to requests
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Handle 401 / 403 responses
let isRefreshing = false;
let failedQueue: Array<{
  resolve: (token: string) => void;
  reject: (err: unknown) => void;
}> = [];

function processQueue(error: unknown, token: string | null) {
  failedQueue.forEach((p) => {
    if (token) p.resolve(token);
    else p.reject(error);
  });
  failedQueue = [];
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const status = error.response?.status;

    if (status === 401 && !originalRequest._retry) {
      // Attempt token refresh before logging out
      const { refreshToken } = useAuthStore.getState();

      if (refreshToken) {
        if (isRefreshing) {
          // Another refresh is in-flight — queue this request
          return new Promise((resolve, reject) => {
            failedQueue.push({
              resolve: (newToken: string) => {
                originalRequest.headers.Authorization = `Bearer ${newToken}`;
                resolve(api(originalRequest));
              },
              reject,
            });
          });
        }

        originalRequest._retry = true;
        isRefreshing = true;

        try {
          const { data } = await axios.post(
            `${API_URL}/api/v1/auth/refresh`,
            { refresh_token: refreshToken },
          );
          const newToken = data.access_token;
          const newRefresh = data.refresh_token || refreshToken;
          const { user } = useAuthStore.getState();
          if (user) {
            useAuthStore.getState().login(newToken, newRefresh, user);
          }
          processQueue(null, newToken);
          originalRequest.headers.Authorization = `Bearer ${newToken}`;
          return api(originalRequest);
        } catch (refreshError) {
          processQueue(refreshError, null);
          useAuthStore.getState().logout();
          // Only hard-redirect if the caller didn't opt out
          if (typeof window !== "undefined" && !originalRequest._skipAuthRedirect) {
            window.location.href = "/login/";
          }
          return Promise.reject(refreshError);
        } finally {
          isRefreshing = false;
        }
      } else {
        // No refresh token available — force logout
        useAuthStore.getState().logout();
        if (typeof window !== "undefined" && !originalRequest._skipAuthRedirect) {
          window.location.href = "/login/";
        }
      }
    } else if (status === 403) {
      // Forbidden — user is authenticated but lacks permission
      if (typeof window !== "undefined") {
        const { toast } = await import("sonner");
        toast.error("You don't have permission to perform this action.");
      }
    }
    return Promise.reject(error);
  }
);

// =============================================================================
// AUTH STORE
// =============================================================================

interface User {
  id: string;
  email: string;
  name: string;
  username?: string;
  display_name?: string;
  bio?: string;
  role?: string;
  subscription_tier: string;
  ai_credits?: number;
  is_admin: boolean;
  is_super_admin: boolean;
  jurisdiction?: string;
  created_at?: string;
}

interface AuthState {
  token: string | null;
  refreshToken: string | null;
  user: User | null;
  isAuthenticated: boolean;
  _hasHydrated: boolean;
  login: (token: string, refreshToken: string, user: User) => void;
  logout: () => void;
  setUser: (user: User) => void;
  setHasHydrated: (state: boolean) => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      refreshToken: null,
      user: null,
      isAuthenticated: false,
      _hasHydrated: false,
      login: (token, refreshToken, user) =>
        set({ token, refreshToken, user, isAuthenticated: true }),
      logout: () =>
        set({
          token: null,
          refreshToken: null,
          user: null,
          isAuthenticated: false,
        }),
      setUser: (user) => set({ user }),
      setHasHydrated: (state) => set({ _hasHydrated: state }),
    }),
    {
      name: "auth-storage",
      storage: {
        getItem: (name) => {
          if (typeof window === "undefined") return null;
          const v = localStorage.getItem(name);
          return v ? JSON.parse(v) : null;
        },
        setItem: (name, value) => {
          if (typeof window !== "undefined") {
            localStorage.setItem(name, JSON.stringify(value));
          }
        },
        removeItem: (name) => {
          if (typeof window !== "undefined") {
            localStorage.removeItem(name);
          }
        },
      },
      onRehydrateStorage: () => (state) => {
        state?.setHasHydrated(true);
      },
    }
  )
);

// =============================================================================
// API FUNCTIONS
// =============================================================================

// Auth
export const authApi = {
  login: async (email: string, password: string, totpCode?: string): Promise<TokenResponse> => {
    const formData = new FormData();
    formData.append("username", email);
    formData.append("password", password);
    if (totpCode) {
      formData.append("totp_code", totpCode);
    }
    const response = await api.post("/auth/login", formData, {
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    });
    return response.data;
  },
  register: async (data: {
    email: string;
    password: string;
    username: string;
    first_name?: string;
    last_name?: string;
    country_code: string;
    jurisdiction: string;
    accepted_terms: boolean;
  }): Promise<TokenResponse> => {
    const response = await api.post("/auth/register", data);
    return response.data;
  },
  me: async (): Promise<UserProfile> => {
    const response = await api.get("/auth/me");
    return response.data;
  },
  refresh: async (refreshToken: string): Promise<TokenResponse> => {
    const response = await api.post("/auth/refresh", { refresh_token: refreshToken });
    return response.data;
  },
  forgotPassword: async (email: string): Promise<MessageResponse> => {
    const response = await api.post("/auth/password/reset-request", { email });
    return response.data;
  },
  resetPassword: async (token: string, newPassword: string): Promise<MessageResponse> => {
    const response = await api.post("/auth/password/reset-confirm", { token, new_password: newPassword });
    return response.data;
  },
};

// Portfolios
export const portfolioApi = {
  list: async (): Promise<{ portfolios: PortfolioResponse[] }> => {
    const response = await api.get("/portfolios");
    return response.data;
  },
  get: async (id: string): Promise<PortfolioResponse> => {
    const response = await api.get(`/portfolios/${id}`);
    return response.data;
  },
  create: async (data: { name: string; description?: string; capital: number; strategy_ids?: string[]; target_allocation?: Record<string, number> }): Promise<PortfolioResponse> => {
    const response = await api.post("/portfolios", data);
    return response.data;
  },
  update: async (id: string, data: { name?: string; description?: string }): Promise<PortfolioResponse> => {
    const response = await api.patch(`/portfolios/${id}`, data);
    return response.data;
  },
  delete: async (id: string): Promise<MessageResponse> => {
    const response = await api.delete(`/portfolios/${id}`);
    return response.data;
  },
  positions: async (id: string): Promise<PositionsResponse> => {
    const response = await api.get(`/portfolios/${id}/positions`);
    return response.data;
  },
  performance: async (id: string, period: string = "1M"): Promise<PerformanceResponse> => {
    const response = await api.get(`/portfolios/${id}/performance?period=${period}`);
    return response.data;
  },
  exportPortfolio: async (id: string, format: "pdf" | "csv" | "excel" | "json" = "pdf"): Promise<Blob> => {
    const response = await api.get(`/portfolios/${id}/export?format=${format}`, {
      responseType: "blob",
    });
    return response.data;
  },
  analyze: async (id: string): Promise<PortfolioAnalysisResponse> => {
    const response = await api.get(`/portfolios/${id}/analysis`);
    return response.data;
  },
  suggestAllocation: async (
    id: string,
    strategyIds: string[],
  ): Promise<{
    portfolio_id: string;
    suggested_allocation: Record<string, number>;
    strategies_used: Array<{
      strategy_id: string;
      strategy_name: string;
      category: string;
      weight: number;
      tickers: string[];
    }>;
    total_tickers: number;
  }> => {
    const response = await api.post(`/portfolios/${id}/suggest-allocation`, {
      strategy_ids: strategyIds,
    });
    return response.data;
  },

  compare: async (portfolioIds: number[]): Promise<PortfolioComparisonResponse> => {
    const response = await api.post("/portfolios/compare", {
      portfolio_ids: portfolioIds,
    });
    return response.data;
  },
  guidedCreate: async (data: GuidedPortfolioPayload): Promise<GuidedPortfolioResponse> => {
    const response = await api.post("/portfolios/guided", data);
    return response.data;
  },
};

// User Preferences / Jurisdiction
export const userApi = {
  updateJurisdiction: async (data: { jurisdiction: string; country_code: string; tax_residency?: string }): Promise<JurisdictionUpdate> => {
    const response = await api.patch("/users/jurisdiction", data);
    return response.data;
  },
  getJurisdictionFeatures: async (): Promise<JurisdictionFeatures> => {
    const response = await api.get("/users/jurisdiction/features");
    return response.data;
  },
  updateProfile: async (data: { display_name?: string; bio?: string }): Promise<UserProfile> => {
    const response = await api.patch("/users/profile", data);
    return response.data;
  },
};

// Compliance / Jurisdiction
export const complianceApi = {
  getUserFeatures: async (): Promise<ComplianceFeaturesResponse> => {
    const response = await api.get("/compliance/features");
    return response.data;
  },
  getDisclaimers: async (): Promise<ComplianceDisclaimersResponse> => {
    const response = await api.get("/compliance/disclaimers");
    return response.data;
  },
  checkFeature: async (feature: string): Promise<{ feature: string; enabled: boolean; message: string }> => {
    const response = await api.get(`/compliance/features/${feature}`);
    return response.data;
  },
  getRiskQuestions: async (): Promise<{ questions: RiskQuestion[] }> => {
    const response = await api.get("/compliance/risk-assessment/questions");
    return response.data;
  },
  submitRiskAssessment: async (
    answers: Record<string, number>,
  ): Promise<RiskAssessmentResponse> => {
    const response = await api.post("/compliance/risk-assessment/submit", { answers });
    return response.data;
  },
};

// Internationalization
export const i18nApi = {
  /** Get supported locales with coverage stats. */
  getLocales: async (): Promise<LocaleListResponse> => {
    const response = await api.get("/i18n/locales");
    return response.data;
  },
  /** Get merged translations for a locale (DB overrides + JSON defaults). */
  getTranslations: async (locale: string): Promise<TranslationsResponse> => {
    const response = await api.get(`/i18n/${locale}`);
    return response.data;
  },
  /** Admin: bulk upsert translations for a locale. */
  updateTranslations: async (
    locale: string,
    translations: Record<string, string>,
    isReviewed = true,
  ): Promise<TranslationUpdateResponse> => {
    const response = await api.patch(`/i18n/admin/${locale}`, {
      translations,
      is_reviewed: isReviewed,
    });
    return response.data;
  },
  /** Admin: get per-locale coverage report. */
  getCoverage: async (): Promise<TranslationCoverageResponse> => {
    const response = await api.get("/i18n/admin/coverage");
    return response.data;
  },
};

// Market Data
export const marketApi = {
  quote: async (symbol: string): Promise<QuoteResponse> => {
    const response = await api.get(`/market/quote/${symbol}`);
    return response.data;
  },
  quotes: async (symbols: string[]): Promise<{ quotes?: Record<string, QuoteResponse> } & Record<string, unknown>> => {
    const response = await api.get(`/market/quotes?symbols=${symbols.join(",")}`);
    return response.data;
  },
  history: async (symbol: string, period: string = "1Y"): Promise<StockHistoryResponse> => {
    const response = await api.get(`/market/history/${symbol}?period=${period}`);
    return response.data;
  },
  search: async (query: string): Promise<TickerSearchResponse> => {
    const response = await api.get(`/market/search?q=${encodeURIComponent(query)}`);
    return response.data;
  },
  globalSearch: async (query: string): Promise<SearchResponse> => {
    const response = await api.get(`/search?q=${encodeURIComponent(query)}`);
    return response.data;
  },
  marketOverview: async (): Promise<MarketOverviewResponse> => {
    const response = await api.get("/market/overview");
    return response.data;
  },
  news: async (limit: number = 20): Promise<MarketNewsResponse> => {
    const response = await api.get(`/market/news?limit=${limit}`);
    return response.data;
  },
  stockNews: async (symbol: string, limit: number = 10): Promise<StockNewsResponse> => {
    const response = await api.get(`/market/news/${symbol}?limit=${limit}`);
    return response.data;
  },
  platformStats: async (): Promise<PlatformStatsResponse> => {
    const response = await api.get("/market/platform-stats");
    return response.data;
  },
  spyChart: async (): Promise<{ data: SpyChartDataPoint[] }> => {
    try {
      // Use the correct endpoint: /market/stocks/{symbol}/chart
      const response = await api.get("/market/stocks/SPY/chart?interval=3M");
      const prices = response.data?.data || [];

      // Transform to chart format with MA20
      interface PricePoint {
        date?: string;
        timestamp?: string;
        close?: number;
        price?: number;
      }
      const data = prices.map((p: PricePoint, i: number, arr: PricePoint[]) => {
        let ma20 = undefined;
        if (i >= 19) {
          const sum = arr.slice(i - 19, i + 1).reduce((acc: number, item: PricePoint) => acc + (item.close || item.price || 0), 0);
          ma20 = sum / 20;
        }
        return {
          date: p.date || p.timestamp,
          value: p.close || p.price || 0,
          ma20,
        };
      });
      return { data };
    } catch (error) {
      // Let the error propagate so TanStack Query exposes isError
      throw error;
    }
  },
};

// Analysis
export const analysisApi = {
  fundamental: async (symbol: string, wacc?: import("@/types/api").WACCInput): Promise<FundamentalAnalysisResponse> => {
    const body: Record<string, unknown> = { symbol };
    if (wacc) body.wacc = wacc;
    const response = await api.post("/analysis/fundamental", body);
    return response.data;
  },
  technical: async (symbol: string): Promise<TechnicalAnalysisResponse> => {
    const response = await api.post("/analysis/technical", { symbol });
    return response.data;
  },
  sentiment: async (symbol: string): Promise<SentimentAnalysisResponse> => {
    const response = await api.post("/analysis/sentiment", { symbol });
    return response.data;
  },
  deep: async (symbol: string, forceRefresh: boolean = false, wacc?: import("@/types/api").WACCInput): Promise<DeepAnalysisResponse> => {
    const body: Record<string, unknown> = { symbol, force_refresh: forceRefresh };
    if (wacc) body.wacc = wacc;
    const response = await api.post("/analysis/deep", body, {
      timeout: 90_000, // 90 s — deep analysis runs 3 AI agents + external data providers
    });
    return response.data;
  },
  committee: async (symbol: string, action: "buy" | "sell" | "hold" = "buy", context?: string): Promise<CommitteeResponse> => {
    const response = await api.post("/analysis/committee", { symbol, action, context }, {
      timeout: 60_000, // 60 s — committee runs multi-agent debate
    });
    return response.data;
  },
  explain: async (concept: string, context?: string, refresh: boolean = false): Promise<ExplainResponse> => {
    const response = await api.post("/analysis/explain", { concept, context, refresh });
    return response.data;
  },
  popularConcepts: async (limit: number = 20): Promise<PopularConceptsResponse> => {
    const response = await api.get(`/analysis/concepts/popular?limit=${limit}`);
    return response.data;
  },
  full: async (symbol: string): Promise<FullAnalysisResponse> => {
    const response = await api.post("/analysis/full", { symbol }, {
      timeout: 90_000, // 90 s — full analysis runs multiple AI agents
    });
    return response.data;
  },
  companyDescription: async (
    symbol: string,
    forceRefresh: boolean = false,
  ): Promise<CompanyDescriptionResponse> => {
    const params = forceRefresh ? "?force_refresh=true" : "";
    const response = await api.get(`/analysis/company-description/${symbol}${params}`, {
      timeout: 60_000, // 60 s — AI generation may take time on first call
    });
    return response.data;
  },
};

// Strategies
export const strategyApi = {
  list: async (): Promise<{ strategies: StrategyResponse[] }> => {
    const response = await api.get("/strategies");
    return response.data;
  },
  get: async (id: string): Promise<StrategyResponse> => {
    const response = await api.get(`/strategies/${id}`);
    return response.data;
  },
  recommendations: async (params: {
    principal: number;
    time_horizon: string;
    risk_level: string;
    investment_goal: string;
    market_region?: string;
  }): Promise<StrategyRecommendationsResponse> => {
    const response = await api.post("/strategies/recommendations", params);
    return response.data;
  },
  alignedStocks: async (strategyIdOrSlug: string, limit: number = 20, minAlignment: number = 40): Promise<AlignedStocksResponse> => {
    const response = await api.get(
      `/strategies/${strategyIdOrSlug}/aligned-stocks?limit=${limit}&min_alignment=${minAlignment}`
    );
    return response.data;
  },
  backtest: async (params: {
    strategy_id: string;
    start_date: string;
    end_date: string;
    initial_capital?: number;
    benchmark?: string;
    mode?: string;
    weighting?: string;
  }, options?: { skipAuthRedirect?: boolean }): Promise<BacktestResponse> => {
    const response = await api.post("/strategies/backtest", params, {
      _skipAuthRedirect: options?.skipAuthRedirect,
    } as any);
    return response.data;
  },
  riskPreview: async (params: {
    allocations: Record<string, number>;
    capital: number;
    strategy_name?: string;
    risk_tolerance?: number;
  }): Promise<RiskPreviewResponse> => {
    const response = await api.post("/strategies/risk-preview", params);
    return response.data;
  },
  exportCsv: async (params: {
    strategy_id: string;
    start_date: string;
    end_date: string;
    initial_capital?: number;
    benchmark?: string;
    mode?: string;
    weighting?: string;
  }): Promise<Blob> => {
    const response = await api.post("/strategies/backtest/export-csv", params, {
      responseType: "blob",
    });
    return response.data;
  },
};

// KPIs & Custom Strategies (§1 Custom Strategy Creator)
export const kpiApi = {
  list: async (category?: string, search?: string): Promise<{ kpis: KPIResponse[] }> => {
    const params = new URLSearchParams();
    if (category) params.append("category", category);
    if (search) params.append("search", search);
    const response = await api.get(`/kpis?${params}`);
    return response.data;
  },
  get: async (id: number): Promise<KPIResponse> => {
    const response = await api.get(`/kpis/${id}`);
    return response.data;
  },
};

export const customStrategyApi = {
  create: async (data: {
    name: string;
    description?: string;
    risk_level: number;
    time_horizon: string;
    investment_category: string;
    kpi_selections: Array<{
      kpi_id: number;
      operator: string;
      threshold_value: number;
      threshold_value_upper?: number;
      priority: number;
    }>;
    is_published?: boolean;
  }): Promise<CustomStrategyResponse> => {
    const response = await api.post("/strategies/custom", data);
    return response.data;
  },
  list: async (): Promise<{ strategies: CustomStrategyResponse[] }> => {
    const response = await api.get("/strategies/custom");
    return response.data;
  },
  get: async (id: number): Promise<CustomStrategyResponse> => {
    const response = await api.get(`/strategies/custom/${id}`);
    return response.data;
  },
  update: async (id: number, data: Record<string, unknown>): Promise<CustomStrategyResponse> => {
    const response = await api.patch(`/strategies/custom/${id}`, data);
    return response.data;
  },
  delete: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/strategies/custom/${id}`);
    return response.data;
  },
  togglePublish: async (id: number): Promise<CustomStrategyResponse> => {
    const response = await api.post(`/strategies/custom/${id}/publish`);
    return response.data;
  },
  community: async (category?: string, sortBy: string = "popular", limit: number = 50): Promise<{ strategies: CustomStrategyResponse[] }> => {
    const params = new URLSearchParams({ sort_by: sortBy, limit: limit.toString() });
    if (category) params.append("category", category);
    const response = await api.get(`/strategies/community?${params}`);
    return response.data;
  },
  previewBacktest: async (data: PreviewBacktestRequest): Promise<PreviewBacktestResponse> => {
    const response = await api.post("/strategies/custom/preview-backtest", data);
    return response.data;
  },
  forkStrategy: async (slugOrId: string | number, name?: string, description?: string): Promise<ForkStrategyResponse> => {
    const body: Record<string, string> = {};
    if (name) body.name = name;
    if (description) body.description = description;
    const response = await api.post(`/strategies/${slugOrId}/fork`, body);
    return response.data;
  },
};

// Community Investing (Phase L)
export const communityApi = {
  getStrategy: async (id: number): Promise<CustomStrategyResponse> => {
    const response = await api.get(`/strategies/community/${id}`);
    return response.data;
  },
  copyStrategy: async (id: number): Promise<{ message: string; strategy: CustomStrategyResponse }> => {
    const response = await api.post(`/strategies/community/${id}/copy`);
    return response.data;
  },
  rateStrategy: async (id: number, stars: number, reviewText?: string): Promise<unknown> => {
    const response = await api.post(`/strategies/community/${id}/ratings`, {
      stars,
      review_text: reviewText || null,
    });
    return response.data;
  },
  getRatings: async (id: number, limit = 50, offset = 0): Promise<{ ratings: StrategyRating[]; total: number }> => {
    const response = await api.get(`/strategies/community/${id}/ratings?limit=${limit}&offset=${offset}`);
    return response.data;
  },
  deleteRating: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/strategies/community/${id}/ratings`);
    return response.data;
  },
  getPerformance: async (id: number, period = "1Y"): Promise<StrategyPerformance> => {
    const response = await api.get(`/strategies/community/${id}/performance?period=${period}`);
    return response.data;
  },
  getCreatorProfile: async (username: string): Promise<CreatorProfile> => {
    const response = await api.get(`/strategies/creators/${username}`);
    return response.data;
  },
  getLeaderboard: async (
    sortBy = "returns",
    period = "1Y",
    category?: string,
    limit = 20
  ): Promise<{ leaderboard: LeaderboardEntry[]; sort_by: string; period: string }> => {
    const params = new URLSearchParams({ sort_by: sortBy, period, limit: limit.toString() });
    if (category) params.append("category", category);
    const response = await api.get(`/strategies/leaderboard?${params}`);
    return response.data;
  },
};

// DRIP & Recurring Investments (Phase L.3)
export const investmentApi = {
  getDRIP: async (portfolioId: number): Promise<DRIPConfig> => {
    const response = await api.get(`/portfolios/${portfolioId}/drip`);
    return response.data;
  },
  setDRIP: async (portfolioId: number, config: { is_enabled: boolean; mode: string }): Promise<DRIPConfig> => {
    const response = await api.put(`/portfolios/${portfolioId}/drip`, config);
    return response.data;
  },
  getDividends: async (portfolioId: number, limit = 50): Promise<{ dividends: DividendEventResponse[]; total: number }> => {
    const response = await api.get(`/portfolios/${portfolioId}/dividends?limit=${limit}`);
    return response.data;
  },
  listRecurring: async (): Promise<{ recurring_investments: RecurringInvestmentResponse[]; total: number }> => {
    const response = await api.get("/recurring-investments");
    return response.data;
  },
  createRecurring: async (data: {
    portfolio_id: number;
    amount: number;
    frequency: string;
    strategy_id?: number;
    start_date?: string;
  }): Promise<RecurringInvestmentResponse> => {
    const response = await api.post("/recurring-investments", data);
    return response.data;
  },
  updateRecurring: async (id: number, data: Record<string, unknown>): Promise<RecurringInvestmentResponse> => {
    const response = await api.patch(`/recurring-investments/${id}`, data);
    return response.data;
  },
  deleteRecurring: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/recurring-investments/${id}`);
    return response.data;
  },
};

// ESG Scoring (§L.3.4)
export const esgApi = {
  getScore: async (symbol: string): Promise<ESGScore> => {
    const response = await api.get(`/esg/${symbol}`);
    return response.data;
  },
  getBatch: async (symbols: string[]): Promise<ESGBatchResponse> => {
    const response = await api.post("/esg/batch", { symbols });
    return response.data;
  },
  getDisclosure: async (symbol: string): Promise<Record<string, unknown>> => {
    const response = await api.get(`/esg/${symbol}/disclosure`);
    return response.data;
  },
  getBenchmark: async (symbol: string): Promise<Record<string, unknown>> => {
    const response = await api.get(`/esg/${symbol}/benchmark`);
    return response.data;
  },
  screen: async (data: {
    symbols: string[];
    min_total_score?: number;
    min_environment_score?: number;
    min_social_score?: number;
    min_governance_score?: number;
    exclude_sectors?: string[];
  }): Promise<ESGScreenResponse> => {
    const response = await api.post("/esg/screen", data);
    return response.data;
  },
};

// Book Recommendations (§2 Affiliate Links)
export const bookApi = {
  getForStrategy: async (strategyId: number, strategyType: string = "system"): Promise<unknown> => {
    const response = await api.get(`/strategies/${strategyId}/books?strategy_type=${strategyType}`);
    return response.data;
  },
  trackClick: async (strategyId: number, bookId: number): Promise<MessageResponse> => {
    const response = await api.post(`/strategies/${strategyId}/books/${bookId}/click`);
    return response.data;
  },
  // Admin
  add: async (strategyId: number, data: Record<string, unknown>, strategyType: string = "system"): Promise<unknown> => {
    const response = await api.post(`/admin/strategies/${strategyId}/books?strategy_type=${strategyType}`, data);
    return response.data;
  },
  update: async (strategyId: number, bookId: number, data: Record<string, unknown>): Promise<unknown> => {
    const response = await api.patch(`/admin/strategies/${strategyId}/books/${bookId}`, data);
    return response.data;
  },
  remove: async (strategyId: number, bookId: number): Promise<MessageResponse> => {
    const response = await api.delete(`/admin/strategies/${strategyId}/books/${bookId}`);
    return response.data;
  },
};

// Options
export const optionsApi = {
  price: async (data: {
    option_type: "call" | "put";
    stock_price: number;
    strike: number;
    days_to_expiry: number;
    volatility: number;
  }): Promise<OptionPriceResponse> => {
    const response = await api.post("/options/price", data);
    return response.data;
  },
  impliedVolatility: async (data: {
    option_type: "call" | "put";
    market_price: number;
    stock_price: number;
    strike: number;
    days_to_expiry: number;
  }): Promise<ImpliedVolatilityResponse> => {
    const response = await api.post("/options/implied-volatility", data);
    return response.data;
  },
  buildStrategy: async (data: {
    strategy_type: string;
    underlying_symbol: string;
    underlying_price: number;
    volatility: number;
    expiration_days: number;
    strike?: number;
    width?: number;
  }): Promise<OptionStrategyResponse> => {
    const response = await api.post("/options/strategy/build", data);
    return response.data;
  },
  analyzeStrategy: async (data: {
    strategy_type: string;
    underlying_symbol: string;
    underlying_price: number;
    volatility: number;
    expiration_days: number;
    strike?: number;
    width?: number;
  }): Promise<OptionStrategyAnalysis> => {
    const response = await api.post("/options/strategy/analyze", data);
    return response.data;
  },
  recommendations: async (
    outlook: string,
    riskTolerance: string,
    stockPrice: number
  ): Promise<OptionRecommendation[]> => {
    const response = await api.get(
      `/options/strategy/recommendations?outlook=${outlook}&risk_tolerance=${riskTolerance}&stock_price=${stockPrice}`
    );
    return response.data;
  },
  strategies: async (): Promise<{ strategies: OptionStrategyInfo[] }> => {
    const response = await api.get("/options/strategies/list");
    return response.data;
  },
  greeksExplain: async (): Promise<GreeksExplainResponse> => {
    const response = await api.get("/options/greeks/explain");
    return response.data;
  },
};

// Crypto
export const cryptoApi = {
  asset: async (symbol: string): Promise<CryptoAsset> => {
    const response = await api.get(`/crypto/asset/${symbol}`);
    return response.data;
  },
  assets: async (symbols: string[]): Promise<CryptoAsset[]> => {
    const response = await api.get(`/crypto/assets?symbols=${symbols.join(",")}`);
    return response.data;
  },
  top: async (limit: number = 20, category?: string): Promise<{ assets: CryptoAsset[] }> => {
    const params = new URLSearchParams({ limit: limit.toString() });
    if (category) params.append("category", category);
    const response = await api.get(`/crypto/top?${params}`);
    return response.data;
  },
  marketOverview: async (): Promise<CryptoMarketOverview> => {
    const response = await api.get("/crypto/market-overview");
    return response.data;
  },
  onChain: async (symbol: string): Promise<CryptoOnChainResponse> => {
    const response = await api.get(`/crypto/on-chain/${symbol}`);
    return response.data;
  },
  recommendations: async (riskTolerance: string, investmentAmount: number): Promise<CryptoRecommendationsResponse> => {
    const response = await api.get(
      `/crypto/recommendations?risk_tolerance=${riskTolerance}&investment_amount=${investmentAmount}`
    );
    return response.data;
  },
  categories: async (): Promise<{ categories: CryptoCategory[] }> => {
    const response = await api.get("/crypto/categories");
    return response.data;
  },
  education: async (): Promise<{ education: CryptoEducationContent[] }> => {
    const response = await api.get("/crypto/education");
    return response.data;
  },
};

// Tax Harvesting
export const taxApi = {
  opportunities: async (data: {
    tax_lots: Array<{
      lot_id: string;
      symbol: string;
      shares: number;
      cost_basis: number;
      purchase_date: string;
      current_price: number;
    }>;
    tax_bracket?: string;
    min_loss_threshold?: number;
    exclude_long_term?: boolean;
  }): Promise<{
    opportunities: TaxOpportunity[];
    total_harvestable_loss?: number;
    estimated_tax_savings?: number;
    annual_loss_limit?: number;
    excess_carryforward?: number;
  }> => {
    const response = await api.post("/tax-harvesting/opportunities", data);
    return response.data;
  },
  recordHarvest: async (data: {
    symbol: string;
    shares_sold: number;
    loss_amount: number;
    sale_date?: string;
  }): Promise<TaxHarvestRecord> => {
    const response = await api.post("/tax-harvesting/record-harvest", data);
    return response.data;
  },
  checkWashSale: async (symbol: string, purchaseDate?: string): Promise<WashSaleCheckResponse> => {
    const response = await api.post("/tax-harvesting/check-wash-sale", {
      symbol,
      purchase_date: purchaseDate,
    });
    return response.data;
  },
  calendar: async (daysBack: number = 60, daysForward: number = 60): Promise<WashSaleCalendarResponse> => {
    const response = await api.get(
      `/tax-harvesting/wash-sale-calendar?days_back=${daysBack}&days_forward=${daysForward}`
    );
    return response.data;
  },
  yearEndStrategy: async (data: {
    tax_lots: Array<{
      lot_id: string;
      symbol: string;
      shares: number;
      cost_basis: number;
      purchase_date: string;
      current_price: number;
    }>;
    realized_gains: number;
    tax_bracket?: string;
  }): Promise<YearEndStrategyResponse> => {
    const response = await api.post("/tax-harvesting/year-end-strategy", data);
    return response.data;
  },
  replacements: async (symbol: string): Promise<ReplacementSecurityResponse[]> => {
    const response = await api.get(`/tax-harvesting/replacement-securities/${symbol}`);
    return response.data;
  },
  rules: async (): Promise<TaxRuleResponse> => {
    const response = await api.get("/tax-harvesting/rules");
    return response.data;
  },
};

// Reports
export const reportsApi = {
  generate: async (
    reportType: string,
    portfolioId: string,
    format: string = "html"
  ): Promise<ReportResult> => {
    const response = await api.post("/reports", {
      report_type: reportType,
      portfolio_id: portfolioId,
      format,
    });
    return response.data;
  },
  list: async (): Promise<{ reports: ReportSummary[] }> => {
    const response = await api.get("/reports");
    return response.data;
  },
  types: async (): Promise<{ report_types: ReportType[]; formats?: string[] }> => {
    const response = await api.get("/reports/types");
    return response.data;
  },
};

// Trading
export const tradingApi = {
  createOrder: async (data: {
    symbol: string;
    side: string;
    quantity: number;
    order_type?: string;
    limit_price?: number;
    stop_price?: number;
    time_in_force?: string;
    portfolio_id?: string;
    extended_hours?: boolean;
  }): Promise<ExecutedOrderResponse> => {
    const response = await api.post("/trading/orders", data);
    return response.data;
  },
  listOrders: async (params?: {
    status_filter?: string;
    side?: string;
    symbol?: string;
    is_paper?: boolean;
    page?: number;
    page_size?: number;
  }): Promise<{ orders: OrderDetailResponse[]; total?: number; page?: number; page_size?: number }> => {
    const response = await api.get("/trading/orders", { params });
    return response.data;
  },
  getOrder: async (orderId: string): Promise<OrderDetailResponse> => {
    const response = await api.get(`/trading/orders/${orderId}`);
    return response.data;
  },
  cancelOrder: async (orderId: string): Promise<CancelOrderResponse> => {
    const response = await api.delete(`/trading/orders/${orderId}`);
    return response.data;
  },
  account: async (): Promise<TradingAccountResponse> => {
    const response = await api.get("/trading/account");
    return response.data;
  },
  positions: async (): Promise<TradingPositionsResponse> => {
    const response = await api.get("/trading/positions");
    return response.data;
  },
  paperPositions: async (): Promise<PaperPositionsResponse> => {
    const response = await api.get("/trading/paper-positions");
    return response.data;
  },
};

// Billing
export const billingApi = {
  getSubscription: async (): Promise<SubscriptionResponse> => {
    const response = await api.get("/billing/subscription");
    return response.data;
  },
  getTiers: async (): Promise<BillingTiersResponse> => {
    const response = await api.get("/billing/tiers");
    return response.data;
  },
  getCredits: async (): Promise<CreditsResponse> => {
    const response = await api.get("/billing/credits");
    return response.data;
  },
  getCreditCosts: async (): Promise<CreditCostsResponse> => {
    const response = await api.get("/billing/credits/costs");
    return response.data;
  },
  getUsage: async (days: number = 30): Promise<UsageResponse> => {
    const response = await api.get("/billing/usage", { params: { days } });
    return response.data;
  },
  getInvoices: async (limit: number = 10): Promise<InvoicesResponse> => {
    const response = await api.get("/billing/invoices", { params: { limit } });
    return response.data;
  },
  purchaseCredits: async (amount: number): Promise<CreditPurchaseResponse> => {
    const response = await api.post("/billing/credits/purchase", { amount });
    return response.data;
  },
  cancelSubscription: async (immediate: boolean = false): Promise<SubscriptionActionResponse> => {
    const response = await api.post("/billing/subscription/cancel", null, {
      params: { immediate },
    });
    return response.data;
  },
  createSubscription: async (tierId: string): Promise<SubscriptionResponse> => {
    const response = await api.post("/billing/subscription", { tier_id: tierId });
    return response.data;
  },
};

// Watchlist (server-side persistence)
export const watchlistApi = {
  list: async (): Promise<WatchlistListResponse> => {
    const response = await api.get("/notifications/watchlist");
    return response.data;
  },
  add: async (params: {
    symbol: string;
    notes?: string;
    target_price_high?: number;
    target_price_low?: number;
    auto_alert?: boolean;
  }): Promise<WatchlistItem> => {
    const response = await api.post("/notifications/watchlist", params);
    return response.data;
  },
  get: async (symbol: string): Promise<WatchlistItem> => {
    const response = await api.get(`/notifications/watchlist/${symbol}`);
    return response.data;
  },
  update: async (
    symbol: string,
    params: {
      notes?: string;
      target_price_high?: number;
      target_price_low?: number;
      auto_alert?: boolean;
    }
  ): Promise<WatchlistItem> => {
    const response = await api.patch(`/notifications/watchlist/${symbol}`, params);
    return response.data;
  },
  remove: async (symbol: string): Promise<MessageResponse> => {
    const response = await api.delete(`/notifications/watchlist/${symbol}`);
    return response.data;
  },
  check: async (symbol: string): Promise<WatchlistCheckResponse> => {
    const response = await api.get(`/notifications/watchlist/${symbol}/check`);
    return response.data;
  },
};

// Admin
export const adminApi = {
  // Users
  listUsers: async (page = 1, pageSize = 50, search?: string): Promise<{ users: AdminUserResponse[]; total?: number; pages?: number }> => {
    const response = await api.get("/admin/users", { params: { page, page_size: pageSize, search } });
    return response.data;
  },
  getUser: async (id: string): Promise<AdminUserResponse> => {
    const response = await api.get(`/admin/users/${id}`);
    return response.data;
  },
  updateUser: async (id: string, data: { role?: string; is_active?: boolean }): Promise<AdminUserResponse> => {
    const response = await api.patch(`/admin/users/${id}`, data);
    return response.data;
  },
  // System
  systemStats: async (): Promise<SystemStatsResponse> => {
    const response = await api.get("/admin/system/stats");
    return response.data;
  },
  systemHealth: async (): Promise<SystemHealthResponse> => {
    const response = await api.get("/admin/system/health");
    return response.data;
  },
  // AI / LLM
  aiUsage: async (days = 7): Promise<AIUsageResponse> => {
    const response = await api.get("/admin/ai/usage", { params: { days } });
    return response.data;
  },
  aiProviders: async (): Promise<{
    providers?: Record<string, { state: string; model: string; enabled: boolean; failure_count: number }>;
    provider_priority?: string[];
    cache_stats?: { active_entries: number; total_hits: number; expired_entries: number };
  }> => {
    const response = await api.get("/admin/ai/providers");
    return response.data;
  },
  aiResetCircuit: async (provider: string): Promise<MessageResponse> => {
    const response = await api.post(`/admin/ai/providers/${provider}/reset-circuit`);
    return response.data;
  },
  aiProviderConfig: async (): Promise<{ configs: AIProviderConfig[] }> => {
    const response = await api.get("/admin/ai/provider-config");
    return response.data;
  },
  updateAiProviderConfig: async (data: {
    primary_provider: string; fallback_provider?: string;
    fallback_enabled?: boolean; max_tokens?: number; temperature?: number;
    gemini_model?: string | null; claude_model?: string | null; grok_model?: string | null;
  }): Promise<AIProviderConfig> => {
    const response = await api.patch("/admin/ai/provider-config", data);
    return response.data;
  },
  aiAvailableModels: async (): Promise<{ models: AIAvailableModels }> => {
    const response = await api.get("/admin/ai/available-models");
    return response.data;
  },
  aiHealthLogs: async (hours = 24, provider?: string): Promise<{
    logs?: AIHealthLog[];
    summary?: Record<string, { total: number; success_rate: number; avg_latency_ms: number }>;
  }> => {
    const response = await api.get("/admin/ai/health-logs", { params: { hours, provider } });
    return response.data;
  },
  // Data providers
  dataProviderStatus: async (): Promise<{ providers?: Record<string, { state: string; success_count: number; failure_count: number }> }> => {
    const response = await api.get("/admin/data-providers/status");
    return response.data;
  },
  resetDataProviderCircuit: async (provider: string): Promise<MessageResponse> => {
    const response = await api.post(`/admin/data-providers/${provider}/reset-circuit`);
    return response.data;
  },
  // Billing
  revenue: async (days = 30): Promise<{ total_revenue: number; active_subscriptions: number; credits_sold: number; mrr: number; breakdown?: Record<string, number> }> => {
    const response = await api.get("/admin/billing/revenue", { params: { days } });
    return response.data;
  },
  grantCredits: async (userId: string, amount: number, reason: string): Promise<MessageResponse> => {
    const response = await api.post("/admin/billing/grant-credits", { user_id: userId, amount, reason });
    return response.data;
  },
  // Audit
  auditLogs: async (page = 1, category?: string): Promise<{ logs: AuditLog[]; total?: number; pages?: number }> => {
    const response = await api.get("/admin/audit/logs", { params: { page, category } });
    return response.data;
  },
  // Alerts
  createAlert: async (data: { title: string; message: string; severity: string }): Promise<AdminAlert> => {
    const response = await api.post("/admin/alerts", data);
    return response.data;
  },
  listAlerts: async (activeOnly = true): Promise<{ alerts: AdminAlert[] }> => {
    const response = await api.get("/admin/alerts", { params: { active_only: activeOnly } });
    return response.data;
  },
  dismissAlert: async (id: number): Promise<MessageResponse> => {
    const response = await api.patch(`/admin/alerts/${id}`);
    return response.data;
  },
  // Feature flags
  featureFlags: async (): Promise<{ flags: FeatureFlag[] }> => {
    const response = await api.get("/admin/feature-flags");
    return response.data;
  },
  setFeatureFlag: async (key: string, value: string): Promise<FeatureFlag> => {
    const response = await api.patch(`/admin/feature-flags/${key}`, { value });
    return response.data;
  },
  // Banners
  createBanner: async (data: { message: string; banner_type: string; link_url?: string; link_text?: string }): Promise<Banner> => {
    const response = await api.post("/admin/banners", data);
    return response.data;
  },
  listBanners: async (activeOnly = true): Promise<{ banners: Banner[] }> => {
    const response = await api.get("/admin/banners", { params: { active_only: activeOnly } });
    return response.data;
  },
  toggleBanner: async (id: number): Promise<Banner> => {
    const response = await api.patch(`/admin/banners/${id}`);
    return response.data;
  },
  // Webhooks
  webhookStatus: async (): Promise<WebhookStatus> => {
    const response = await api.get("/admin/integrations/webhooks");
    return response.data;
  },
  // Cost Dashboard
  costSummary: async (days = 30): Promise<CostSummaryResponse> => {
    const response = await api.get("/admin/cost-dashboard/summary", { params: { days } });
    return response.data;
  },
  costDaily: async (days = 30): Promise<CostDailyResponse> => {
    const response = await api.get("/admin/cost-dashboard/daily", { params: { days } });
    return response.data;
  },
  costByProvider: async (days = 30, provider?: string): Promise<CostByProviderResponse> => {
    const response = await api.get("/admin/cost-dashboard/by-provider", { params: { days, provider } });
    return response.data;
  },
  costVsRevenue: async (days = 30): Promise<CostVsRevenueResponse> => {
    const response = await api.get("/admin/cost-dashboard/vs-revenue", { params: { days } });
    return response.data;
  },
  // SDLC Agents
  sdlcAgents: async (): Promise<SDLCAgentsResponse> => {
    const response = await api.get("/admin/sdlc/agents");
    return response.data;
  },
  sdlcUpdateTokenBudget: async (
    agentName: string,
    tokenBudget: number | null,
  ): Promise<{ agent_name: string; token_budget: number; has_custom_budget: boolean }> => {
    const response = await api.put(`/admin/sdlc/agents/${agentName}/token-budget`, {
      token_budget: tokenBudget,
    });
    return response.data;
  },
  sdlcRuns: async (
    page = 1,
    pageSize = 20,
  ): Promise<{ runs: SDLCTaskRunSummary[]; total: number; pages: number }> => {
    const response = await api.get("/admin/sdlc/runs", {
      params: { page, page_size: pageSize },
    });
    return response.data;
  },
  sdlcRunDetail: async (runId: string): Promise<SDLCTaskRunDetail> => {
    const response = await api.get(`/admin/sdlc/runs/${runId}`);
    return response.data;
  },
  sdlcAgentRunHistory: async (
    agentName: string,
    page = 1,
    pageSize = 20,
  ): Promise<{
    agent_name: string;
    runs: SDLCAgentRunHistoryItem[];
    total: number;
    pages: number;
  }> => {
    const response = await api.get(`/admin/sdlc/agent-runs/${agentName}`, {
      params: { page, page_size: pageSize },
    });
    return response.data;
  },
  sdlcProcessing: async (): Promise<SDLCProcessingResponse> => {
    const response = await api.get("/admin/sdlc/processing");
    return response.data;
  },

  // ── Audit System ──────────────────────────────────────────────────────
  sdlcTriggerAudit: async (): Promise<{ report_id: string; status: string; message: string }> => {
    const response = await api.post("/admin/sdlc/audit");
    return response.data;
  },
  sdlcAuditReports: async (
    limit = 20,
    offset = 0,
  ): Promise<{ reports: AuditReportSummary[]; total: number }> => {
    const response = await api.get("/admin/sdlc/audit/reports", {
      params: { limit, offset },
    });
    return response.data;
  },
  sdlcAuditReport: async (reportId: string): Promise<AuditReportFull> => {
    const response = await api.get(`/admin/sdlc/audit/reports/${reportId}`);
    return response.data;
  },
  sdlcAuditDelta: async (
    reportId: string,
  ): Promise<{ new: AuditFinding[]; resolved: AuditFinding[]; unchanged_count: number } | null> => {
    const response = await api.get(`/admin/sdlc/audit/reports/${reportId}/delta`);
    return response.data;
  },
  sdlcTriggerFix: async (
    reportId: string,
    instructions: string,
    dryRun: boolean,
  ): Promise<{ task_id: string; status: string; message: string }> => {
    const response = await api.post("/admin/sdlc/audit/fix", {
      report_id: reportId,
      instructions,
      dry_run: dryRun,
    });
    return response.data;
  },
};

// News
export const newsApi = {
  market: async (limit = 20, category?: string): Promise<MarketNewsResponse> => {
    const params: Record<string, string | number> = { limit };
    if (category && category !== "all") params.category = category;
    const response = await api.get("/market/news", { params });
    return response.data;
  },
  stock: async (symbol: string): Promise<StockNewsResponse> => {
    const response = await api.get(`/market/news/${symbol}`);
    return response.data;
  },
};

// ── §3 Broker Integration API ───────────────────────────────────────────────
export const brokerApi = {
  connect: async (provider: string, brokerage_name?: string): Promise<BrokerConnectResponse> => {
    const response = await api.post("/broker/connect", { provider, brokerage_name }, {
      timeout: 45_000, // 45 s — SnapTrade register + login may be slow
    });
    return response.data;
  },
  confirmCallback: async (authorizationId: string): Promise<MessageResponse> => {
    const response = await api.post("/broker/callback-confirm", { authorization_id: authorizationId });
    return response.data;
  },
  connections: async (): Promise<{ connections: BrokerConnection[] }> => {
    const response = await api.get("/broker/connections");
    return response.data;
  },
  disconnect: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/broker/connections/${id}`);
    return response.data;
  },
  account: async (): Promise<BrokerAccountResponse> => {
    const response = await api.get("/broker/account");
    return response.data;
  },
  positions: async (): Promise<{ positions: BrokerPosition[] }> => {
    const response = await api.get("/broker/positions");
    return response.data;
  },
  placeOrder: async (order: {
    symbol: string;
    side: "buy" | "sell";
    quantity: number;
    order_type?: string;
    limit_price?: number;
  }): Promise<BrokerOrderResponse> => {
    const response = await api.post("/broker/orders", order);
    return response.data;
  },
  orderImpact: async (order: {
    symbol: string;
    side: string;
    quantity: number;
    order_type?: string;
    limit_price?: number;
    stop_price?: number;
    asset_class?: string;
    option_type?: string;
    strike_price?: number;
    expiry_date?: string;
    time_in_force?: string;
    fractional?: boolean;
    mode?: "paper" | "live";
  }): Promise<OrderImpactResponse> => {
    const response = await api.post("/broker/orders/impact", order);
    return response.data;
  },
  executeChecked: async (data: {
    trade_id: string;
    symbol: string;
    side: string;
    quantity: number;
    estimated_total?: number;
    portfolio_id?: number;
    order_type?: string;
    limit_price?: number;
    stop_price?: number;
    asset_class?: string;
    option_type?: string;
    strike_price?: number;
    expiry_date?: string;
    time_in_force?: string;
    fractional?: boolean;
    mode?: "paper" | "live";
  }): Promise<BrokerOrderResponse> => {
    const response = await api.post("/broker/orders/execute", data);
    return response.data;
  },
  orders: async (limit = 50): Promise<{ orders: BrokerOrderResponse[] }> => {
    const response = await api.get("/broker/orders", { params: { limit } });
    return response.data;
  },
  cancelOrder: async (orderId: string): Promise<MessageResponse> => {
    const response = await api.delete(`/broker/orders/${orderId}`);
    return response.data;
  },
  resetPaper: async (): Promise<MessageResponse & { balance?: number }> => {
    const response = await api.post("/broker/paper/reset");
    return response.data;
  },
  health: async (): Promise<BrokerHealthResponse> => {
    const response = await api.get("/broker/health");
    return response.data;
  },
  providers: async (): Promise<{ providers?: Record<string, { available?: boolean; [k: string]: unknown }>; [k: string]: unknown }> => {
    const response = await api.get("/broker/providers");
    return response.data;
  },
  // v7.0 additions
  syncPositions: async (connectionId: number): Promise<SyncResult> => {
    const response = await api.post(`/broker/sync/${connectionId}`);
    return response.data;
  },
  syncedPositions: async (connectionId?: number): Promise<{ positions: SyncedPosition[] }> => {
    const params = connectionId ? { connection_id: connectionId } : {};
    const response = await api.get("/broker/synced-positions", { params });
    return response.data;
  },
  trackPosition: async (positionId: number, portfolioId: number, strategyId?: number): Promise<SyncedPosition> => {
    const params: Record<string, number> = { portfolio_id: portfolioId };
    if (strategyId) params.strategy_id = strategyId;
    const response = await api.patch(`/broker/synced-positions/${positionId}/track`, null, { params });
    return response.data;
  },
  rebalancePrefs: async (portfolioId: number): Promise<RebalancePrefsResponse> => {
    const response = await api.get(`/broker/rebalance-prefs/${portfolioId}`);
    return response.data;
  },
  setRebalancePrefs: async (portfolioId: number, prefs: {
    mode?: string;
    frequency?: string;
    drift_threshold?: number;
    unsuitable_action?: string;
    event_triggers?: Record<string, boolean>;
    max_trade_size?: number | null;
    excluded_sectors?: string[];
    is_active?: boolean;
  }): Promise<RebalancePrefsResponse> => {
    const response = await api.patch(`/broker/rebalance-prefs/${portfolioId}`, prefs);
    return response.data;
  },
  rebalanceAnalysis: async (portfolioId: number): Promise<RebalanceAnalysisResponse> => {
    const response = await api.get(`/broker/rebalance-analysis/${portfolioId}`);
    return response.data;
  },
  rebalanceHistory: async (portfolioId: number, limit = 50): Promise<{ actions?: RebalanceHistoryEntry[] } & Record<string, unknown>> => {
    const response = await api.get(`/broker/rebalance-history/${portfolioId}`, { params: { limit } });
    return response.data;
  },
  rebalanceExecute: async (portfolioId: number): Promise<MessageResponse & { halted?: boolean; reason?: string; actions_total?: number; executed?: number; saved?: number }> => {
    const response = await api.post(`/broker/rebalance-execute/${portfolioId}`);
    return response.data;
  },
  rebalanceApprove: async (actionId: number): Promise<MessageResponse> => {
    const response = await api.post(`/broker/rebalance-approve/${actionId}`);
    return response.data;
  },
  rebalanceReject: async (actionId: number): Promise<MessageResponse> => {
    const response = await api.post(`/broker/rebalance-reject/${actionId}`);
    return response.data;
  },
  // D1: Batch orders (Apply Strategy)
  batchOrders: async (portfolioId: number, orders: Array<{
    symbol: string;
    side: "buy" | "sell";
    quantity: number;
    order_type?: string;
    limit_price?: number;
  }>): Promise<BrokerOrderResponse[]> => {
    const response = await api.post("/broker/orders/batch", { portfolio_id: portfolioId, orders });
    return response.data;
  },
};

// ── §9 Advanced Analytics API ───────────────────────────────────────────────
export const analyticsApi = {
  ohlcv: async (ticker: string, timeframe = "1D", limit = 500): Promise<OHLCVResponse> => {
    const response = await api.get(`/analytics/ohlcv/${ticker}`, { params: { timeframe, limit } });
    return response.data;
  },
  indicators: async (ticker: string, indicators: string, timeframe = "1D", params?: string): Promise<IndicatorsResponse> => {
    const response = await api.get(`/analytics/indicators/${ticker}`, {
      params: { indicators, timeframe, params },
    });
    return response.data;
  },
  supportResistance: async (ticker: string, period = "3M", method = "pivot_cluster"): Promise<SupportResistanceResponse> => {
    const response = await api.post("/analytics/support-resistance", { ticker, period, method });
    return response.data;
  },
  chartState: async (ticker: string): Promise<ChartStateResponse> => {
    const response = await api.get(`/analytics/chart-state/${ticker}`);
    return response.data;
  },
  saveChartState: async (ticker: string, state: Record<string, unknown>): Promise<ChartStateResponse> => {
    const response = await api.put(`/analytics/chart-state/${ticker}`, state);
    return response.data;
  },
  compare: async (tickers: string[], timeframe = "1D", limit = 250): Promise<CompareResponse> => {
    const response = await api.get("/analytics/compare", {
      params: { tickers: tickers.join(","), timeframe, limit },
    });
    return response.data;
  },
};

// ── §10 News & AI Signal API ────────────────────────────────────────────────
export const newsSignalApi = {
  getNews: async (ticker: string, limit = 20): Promise<{ articles?: NewsArticle[]; news?: NewsArticle[] }> => {
    const response = await api.get(`/news/${ticker}`, { params: { limit } });
    return response.data;
  },
  generateSignal: async (ticker: string): Promise<NewsSignal> => {
    const response = await api.post(`/news/${ticker}/signal`);
    return response.data;
  },
  getCachedSignal: async (ticker: string): Promise<NewsSignal> => {
    const response = await api.get(`/news/${ticker}/signal`);
    return response.data;
  },
  compareWithSentiment: async (ticker: string, sentiment_score: number): Promise<{
    news_sentiment?: string;
    ai_signal?: string;
    alignment?: string;
    interpretation?: string;
  }> => {
    const response = await api.post(`/news/${ticker}/compare`, { sentiment_score });
    return response.data;
  },
  createAlert: async (ticker: string, alert_type = "strong_signal"): Promise<NewsAlert> => {
    const response = await api.post("/news/alerts", { ticker, alert_type });
    return response.data;
  },
  listAlerts: async (): Promise<{ alerts: NewsAlert[] }> => {
    const response = await api.get("/news/alerts");
    return response.data;
  },
  removeAlert: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/news/alerts/${id}`);
    return response.data;
  },
};

// Data Export / GDPR
export const dataExportApi = {
  createExport: async (format: string = "json", scope: string = "full"): Promise<ExportJob> => {
    const response = await api.post("/data/export", { format, scope });
    return response.data;
  },
  getExportStatus: async (jobId: string): Promise<ExportJob> => {
    const response = await api.get(`/data/export/${jobId}`);
    return response.data;
  },
  downloadExport: async (jobId: string): Promise<Blob> => {
    const response = await api.get(`/data/export/${jobId}/download`, { responseType: "blob" });
    return response.data;
  },
  listExports: async (): Promise<ExportJob[]> => {
    const response = await api.get("/data/export");
    return response.data;
  },
  requestGdprExport: async (): Promise<MessageResponse> => {
    const response = await api.post("/data/gdpr/request-data");
    return response.data;
  },
  requestAccountDeletion: async (confirm: boolean = false): Promise<MessageResponse> => {
    const response = await api.delete(`/data/gdpr/delete-account?confirm=${confirm}`);
    return response.data;
  },
};

// Notifications & Alerts
export const alertsApi = {
  list: async (status?: string, alertType?: string): Promise<{ alerts: UserAlert[] }> => {
    const params: Record<string, string> = {};
    if (status) params.status = status;
    if (alertType) params.alert_type = alertType;
    const response = await api.get("/alerts/", { params });
    return response.data;
  },
  create: async (data: {
    alert_type: string;
    ticker?: string;
    threshold?: number;
    keyword?: string;
    delivery?: string;
    note?: string;
    expires_at?: string;
    indicator_params?: {
      period?: number;
      sma_short?: number;
      sma_long?: number;
      bb_window?: number;
      bb_std?: number;
    };
  }): Promise<UserAlert> => {
    const response = await api.post("/alerts/", data);
    return response.data;
  },
  get: async (id: number): Promise<UserAlert> => {
    const response = await api.get(`/alerts/${id}`);
    return response.data;
  },
  update: async (id: number, data: Record<string, unknown>): Promise<UserAlert> => {
    const response = await api.patch(`/alerts/${id}`, data);
    return response.data;
  },
  delete: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/alerts/${id}`);
    return response.data;
  },
  acknowledge: async (id: number): Promise<MessageResponse> => {
    const response = await api.post(`/alerts/${id}/acknowledge`);
    return response.data;
  },
  dismiss: async (id: number): Promise<MessageResponse> => {
    const response = await api.post(`/alerts/${id}/dismiss`);
    return response.data;
  },
  // In-app notifications
  listNotifications: async (unreadOnly: boolean = false): Promise<{ notifications: Notification[] }> => {
    const response = await api.get("/notifications", { params: { unread_only: unreadOnly } });
    return response.data;
  },
  getUnreadCount: async (): Promise<UnreadCountResponse> => {
    const response = await api.get("/notifications/unread-count");
    return response.data;
  },
  markRead: async (id: number): Promise<MessageResponse> => {
    const response = await api.post(`/notifications/${id}/read`);
    return response.data;
  },
  markAllRead: async (): Promise<MessageResponse> => {
    const response = await api.post("/notifications/read-all");
    return response.data;
  },
  deleteNotification: async (id: number): Promise<MessageResponse> => {
    const response = await api.delete(`/notifications/${id}`);
    return response.data;
  },
};

// API Keys
export const apiKeysApi = {
  create: async (data: {
    name: string;
    scopes?: string[];
    scope_bundle?: string;
    expires_in_days?: number;
  }): Promise<ApiKeyCreateResponse> => {
    const response = await api.post("/api-keys", data);
    return response.data;
  },
  list: async (activeOnly: boolean = true): Promise<ApiKeyInfo[]> => {
    const response = await api.get("/api-keys", { params: { active_only: activeOnly } });
    return response.data;
  },
  listScopes: async (): Promise<ApiScope[]> => {
    const response = await api.get("/api-keys/scopes");
    return response.data;
  },
  get: async (keyId: string): Promise<ApiKeyInfo> => {
    const response = await api.get(`/api-keys/${keyId}`);
    return response.data;
  },
  updateScopes: async (keyId: string, scopes: string[]): Promise<ApiKeyInfo> => {
    const response = await api.patch(`/api-keys/${keyId}/scopes`, { scopes });
    return response.data;
  },
  rotate: async (keyId: string): Promise<ApiKeyCreateResponse> => {
    const response = await api.post(`/api-keys/${keyId}/rotate`);
    return response.data;
  },
  revoke: async (keyId: string): Promise<MessageResponse> => {
    const response = await api.post(`/api-keys/${keyId}/revoke`);
    return response.data;
  },
  delete: async (keyId: string): Promise<MessageResponse> => {
    const response = await api.delete(`/api-keys/${keyId}`);
    return response.data;
  },
};

// ── Phase M: SEC EDGAR API ──────────────────────────────────────────────────
export const secApi = {
  filings: async (ticker: string, filingType?: string, count = 10): Promise<{ ticker: string; filings: Array<{ filed: string; form: string; description: string; url: string }> }> => {
    const params: Record<string, string | number> = { count };
    if (filingType) params.filing_type = filingType;
    const response = await api.get(`/sec/${ticker}/filings`, { params });
    return response.data;
  },
  insiderTransactions: async (ticker: string, months = 6): Promise<{ ticker: string; transactions: Array<{ insider_name: string; title: string; transaction_type: string; shares: number; price_per_share: number; total_value: number; date: string; ownership_type: string }> }> => {
    const response = await api.get(`/sec/${ticker}/insider-transactions`, { params: { months } });
    return response.data;
  },
  financials: async (ticker: string): Promise<{ ticker: string; financials: Record<string, unknown> }> => {
    const response = await api.get(`/sec/${ticker}/financials`);
    return response.data;
  },
  sentiment: async (ticker: string, filingType = "10-K"): Promise<{ ticker: string; sentiment: Record<string, unknown> }> => {
    const response = await api.get(`/sec/${ticker}/sentiment`, { params: { filing_type: filingType } });
    return response.data;
  },
};

// ── Market Movers API ────────────────────────────────────────────────────────
export const marketMoversApi = {
  /** Daily gainers, losers, and most active stocks. */
  all: async (): Promise<import("@/types/api").MarketMoversResponse> => {
    const response = await api.get("/market-movers/all");
    return response.data;
  },
  /** Sector performance data. */
  sectors: async (): Promise<import("@/types/api").SectorPerformanceResponse> => {
    const response = await api.get("/market-movers/sectors");
    return response.data;
  },
  /** Sector heatmap with market-cap sizing and daily change colouring. */
  heatmap: async (
    index: string = "sp500",
  ): Promise<import("@/types/api").HeatmapResponse> => {
    const response = await api.get("/market-movers/heatmap", {
      params: { index },
    });
    return response.data;
  },
};

// ── Calendars API ───────────────────────────────────────────────────────────
export const calendarsApi = {
  /** Upcoming earnings releases. */
  earnings: async (params?: {
    from?: string;
    to?: string;
    symbol?: string;
  }): Promise<import("@/types/api").EarningsCalendarResponse> => {
    const response = await api.get("/calendars/earnings", { params });
    return response.data;
  },
  /** Upcoming dividend dates. */
  dividends: async (params?: {
    from?: string;
    to?: string;
  }): Promise<import("@/types/api").DividendCalendarResponse> => {
    const response = await api.get("/calendars/dividends", { params });
    return response.data;
  },
  /** Upcoming IPO filings. */
  ipo: async (params?: {
    from?: string;
    to?: string;
  }): Promise<import("@/types/api").IPOCalendarResponse> => {
    const response = await api.get("/calendars/ipo", { params });
    return response.data;
  },
  /** Economic events (FOMC, CPI, jobs, etc.). */
  economic: async (params?: {
    from?: string;
    to?: string;
  }): Promise<import("@/types/api").EconomicCalendarResponse> => {
    const response = await api.get("/calendars/economic", { params });
    return response.data;
  },
};

// ── Stock Comparison API ────────────────────────────────────────────────────
export const stockCompareApi = {
  /** Compare 2-5 stocks side-by-side (profiles, metrics, normalised prices). */
  compare: async (
    symbols: string[],
    period: string = "1Y",
  ): Promise<import("@/types/api").StockCompareResponse> => {
    const response = await api.get("/market/compare", {
      params: { symbols: symbols.join(","), period },
    });
    return response.data;
  },
};

// ── Phase M: Macro & Economic Data API ──────────────────────────────────────
export const macroApi = {
  dashboard: async (): Promise<{
    indicators: Record<string, { value: number; date: string; name: string }>;
    signals: Record<string, string>;
    recession_probability: number;
    last_updated: string;
  }> => {
    const response = await api.get("/macro/dashboard");
    return response.data;
  },
  series: async (seriesId: string, limit = 100): Promise<{ series_id: string; data: Array<{ date: string; value: number }> }> => {
    const response = await api.get(`/macro/series/${seriesId}`, { params: { limit } });
    return response.data;
  },
  multipleSeries: async (ids: string[]): Promise<Record<string, Array<{ date: string; value: number }>>> => {
    const response = await api.get("/macro/series", { params: { ids: ids.join(",") } });
    return response.data;
  },
  upcomingEarnings: async (daysAhead = 14): Promise<{ earnings: Array<{ ticker: string; date: string; estimate_eps?: number }> }> => {
    const response = await api.get("/macro/earnings/upcoming", { params: { days_ahead: daysAhead } });
    return response.data;
  },
  earningsHistory: async (ticker: string): Promise<{ ticker: string; history: Record<string, unknown> }> => {
    const response = await api.get(`/macro/earnings/${ticker}`);
    return response.data;
  },
  optionsSentiment: async (ticker: string): Promise<{ ticker: string; put_call_ratio: number; sentiment: string }> => {
    const response = await api.get(`/macro/options/${ticker}/sentiment`);
    return response.data;
  },
  international: async (region: string = "eurozone"): Promise<InternationalMacroResponse> => {
    const response = await api.get("/macro/international", { params: { region } });
    return response.data;
  },
  regime: async (): Promise<MacroRegimeResponse> => {
    const response = await api.get("/macro/regime");
    return response.data;
  },
  providers: async (): Promise<{ fred: string; dbnomics: string }> => {
    const response = await api.get("/macro/providers");
    return response.data;
  },
  rateCurrent: async (country: string = "US"): Promise<MacroRateCurrentResponse> => {
    const response = await api.get("/macro/rate/current", { params: { country } });
    return response.data;
  },
};

// ── Phase M: Entry-Exit Zones + Monte Carlo API ─────────────────────────────
export interface EntryExitZone {
  low: number;
  high: number;
  center: number;
  confluence: number;
  confidence: number;
  risk_reward?: number;
}

export interface EntryExitZonesResponse {
  ticker: string;
  current_price: number;
  entry_zones: EntryExitZone[];
  exit_zones: EntryExitZone[];
  stop_loss: number;
  atr: number;
  rsi: number | null;
  fibonacci: {
    retracement: Record<string, number>;
    extensions: Record<string, number>;
    swing_high: number;
    swing_low: number;
  };
}

export interface TickerMonteCarloResponse {
  ticker: string;
  current_price: number;
  num_simulations: number;
  time_horizon_days: number;
  expected_return: number;
  volatility: number;
  percentiles: Record<string, number[]>;
  median_final_value: number;
  mean_final_value: number;
  probability_of_loss: number;
  probability_of_gain_10: number;
  probability_of_gain_20: number;
  var_95: number;
  cvar_95: number;
  confidence: number;
}

export const advancedAnalyticsApi = {
  entryExitZones: async (
    ticker: string,
    period = "3M",
  ): Promise<EntryExitZonesResponse> => {
    const response = await api.post("/analytics/entry-exit-zones", {
      ticker,
      period,
    });
    return response.data;
  },
  monteCarlo: async (
    ticker: string,
    params?: {
      num_simulations?: number;
      time_horizon_days?: number;
    },
  ): Promise<TickerMonteCarloResponse> => {
    const response = await api.post(
      "/analytics/monte-carlo",
      { ticker, ...params },
      { timeout: 60_000 },
    );
    return response.data;
  },
};

// ── Phase N.1: AI Chat API ──────────────────────────────────────────────────
export interface ChatConversationSummary {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface ChatConversationDetail {
  id: number;
  title: string;
  messages: ChatMessage[];
}

export const chatApi = {
  sendMessage: async (
    message: string,
    conversationId?: number,
    context?: { page?: string; portfolio_id?: number; strategy_id?: number },
  ): Promise<Response> => {
    const token = useAuthStore.getState().token;
    const baseURL = api.defaults.baseURL || "";
    const response = await fetch(`${baseURL}/ai/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        message,
        conversation_id: conversationId,
        context,
      }),
    });
    if (!response.ok) throw new Error(`Chat failed: ${response.status}`);
    return response; // caller reads response.body as ReadableStream
  },

  listConversations: (): Promise<{
    conversations: ChatConversationSummary[];
  }> => api.get("/ai/chat/conversations").then((r) => r.data),

  getConversation: (
    id: number,
  ): Promise<{ conversation: ChatConversationDetail }> =>
    api.get(`/ai/chat/conversations/${id}`).then((r) => r.data),

  deleteConversation: (id: number): Promise<void> =>
    api.delete(`/ai/chat/conversations/${id}`).then((r) => r.data),
};

// ── Phase N.3: Stress Testing & Scenario Analysis API ───────────────────────
export interface StressTestResult {
  scenario: string;
  scenario_name: string;
  projected_return: number;
  max_drawdown: number;
  recovery_time_months: number;
  portfolio_impact: number;
  risk_metrics: Record<string, number>;
  sector_impacts: Record<string, number>;
  holdings_impact: Array<{
    ticker: string;
    weight: number;
    sector: string;
    projected_return: number;
    impact: number;
  }>;
}

export const stressTestApi = {
  runTest: (data: {
    portfolio_id?: number;
    holdings?: Array<{ ticker: string; weight: number; value?: number }>;
    scenario: string;
    parameters?: Record<string, unknown>;
  }): Promise<StressTestResult> =>
    api.post('/analytics/stress-test', data).then(r => r.data),
  listScenarios: (): Promise<{ scenarios: Array<{ id: string; name: string; description: string; period: string }> }> =>
    api.get('/analytics/stress-test/scenarios').then(r => r.data),
  listFactors: (): Promise<{ factors: Array<{ id: string; name: string; description: string }> }> =>
    api.get('/analytics/stress-test/factors').then(r => r.data),
};

// ── Phase N.2: Community Trading via Messaging API ──────────────────────────
export interface CommunitySignal {
  id: number;
  leader_user_id: number;
  ticker: string;
  action: string;
  allocation_pct: number | null;
  rationale: string | null;
  strategy_id: number | null;
  deep_link_token: string;
  created_at: string;
  expires_at: string;
  is_active: boolean;
  follow_count?: number;
  leader_name?: string;
}

export const signalsApi = {
  create: (data: { ticker: string; action: string; allocation_pct?: number; rationale?: string; strategy_id?: number }): Promise<{ signal: CommunitySignal }> =>
    api.post('/signals', data).then(r => r.data),
  list: (params?: { action?: string; leader_id?: number; ticker?: string; limit?: number; offset?: number }): Promise<{ signals: CommunitySignal[]; total: number }> =>
    api.get('/signals', { params }).then(r => r.data),
  myCreated: (): Promise<{ signals: CommunitySignal[] }> =>
    api.get('/signals/my/created').then(r => r.data),
  myFollowed: (): Promise<{ signals: CommunitySignal[] }> =>
    api.get('/signals/my/followed').then(r => r.data),
  getByToken: (token: string): Promise<{ signal: CommunitySignal }> =>
    api.get(`/signals/${token}`).then(r => r.data),
  follow: (signalId: number, data?: { shares_traded?: number; execution_price?: number }): Promise<unknown> =>
    api.post(`/signals/${signalId}/follow`, data ?? {}).then(r => r.data),
  shareLinks: (signalId: number): Promise<{ whatsapp_url: string; telegram_url: string; signal_url: string; message_text: string }> =>
    api.get(`/signals/${signalId}/share-links`).then(r => r.data),
};

// Content (public — no auth required)
export const contentApi = {
  getFeatures: (): Promise<ContentFeaturesResponse> =>
    api.get("/content/features").then(r => r.data),
  getSupportFaq: (): Promise<ContentFAQResponse> =>
    api.get("/content/faq/support").then(r => r.data),
  getPricingFaq: (): Promise<ContentFAQResponse> =>
    api.get("/content/faq/pricing").then(r => r.data),
  getLearnTopics: (): Promise<ContentLearnResponse> =>
    api.get("/content/learn").then(r => r.data),
  getDocs: (): Promise<ContentDocsResponse> =>
    api.get("/content/docs").then(r => r.data),
  getCreditPackages: (): Promise<ContentCreditPackagesResponse> =>
    api.get("/content/credit-packages").then(r => r.data),
  getPricingFeatures: (): Promise<ContentPricingFeaturesResponse> =>
    api.get("/content/pricing-features").then(r => r.data),
};

// Signal Distribution
export const signalDistributionApi = {
  getLists: (): Promise<{ lists: SignalDistributionList[] }> =>
    api.get('/signal-distribution/lists').then(r => r.data),
  getList: (id: string): Promise<SignalDistributionList & { members: SignalDistributionMember[] }> =>
    api.get(`/signal-distribution/lists/${id}`).then(r => r.data),
  createList: (data: { name: string; description?: string }): Promise<SignalDistributionList> =>
    api.post('/signal-distribution/lists', data).then(r => r.data),
  updateList: (id: string, data: { name?: string; description?: string }): Promise<SignalDistributionList> =>
    api.put(`/signal-distribution/lists/${id}`, data).then(r => r.data),
  deleteList: (id: string): Promise<{ message: string }> =>
    api.delete(`/signal-distribution/lists/${id}`).then(r => r.data),
  addMember: (listId: string, data: { name: string; whatsapp_number: string; email?: string }): Promise<SignalDistributionMember> =>
    api.post(`/signal-distribution/lists/${listId}/members`, data).then(r => r.data),
  removeMember: (listId: string, memberId: string): Promise<{ message: string }> =>
    api.delete(`/signal-distribution/lists/${listId}/members/${memberId}`).then(r => r.data),
  sendSignal: (data: { signal_id: number; list_ids: string[] }): Promise<{ signal_id: number; total_sent: number; total_failed: number }> =>
    api.post('/signal-distribution/send', data).then(r => r.data),
  getDeliveryStatus: (signalId: number): Promise<SignalDeliveryStatus> =>
    api.get(`/signal-distribution/sends/${signalId}`).then(r => r.data),
};

// Unified Positions (cross-portfolio flat view)
export const positionsApi = {
  list: (params?: {
    source?: string;
    is_paper?: boolean;
    portfolio_id?: number;
    include_deleted?: boolean;
  }): Promise<UnifiedPositionsResponse> => {
    const q = new URLSearchParams();
    if (params?.source) q.set('source', params.source);
    if (params?.is_paper !== undefined) q.set('is_paper', String(params.is_paper));
    if (params?.portfolio_id) q.set('portfolio_id', String(params.portfolio_id));
    if (params?.include_deleted) q.set('include_deleted', 'true');
    const qs = q.toString();
    return api.get(`/positions${qs ? `?${qs}` : ''}`).then(r => r.data);
  },
  detail: (positionId: number): Promise<UnifiedPosition> =>
    api.get(`/positions/${positionId}`).then(r => r.data),
  update: (positionId: number, data: PositionUpdateRequest): Promise<UnifiedPosition> =>
    api.patch(`/positions/${positionId}`, data).then(r => r.data),
  bundle: (data: BundlePositionsRequest): Promise<BundlePositionsResponse> =>
    api.post('/positions/bundle', data).then(r => r.data),
  refreshPrices: (tickers?: string[]): Promise<{ updated: number; tickers: string[]; message: string }> =>
    api.post('/positions/prices', { tickers: tickers || null }).then(r => r.data),
  analytics: (portfolioId: number | string): Promise<PortfolioAnalyticsResponse> =>
    api.post(`/positions/${portfolioId}/analytics`).then(r => r.data),
};

// Robo-Advisor
export const roboAdvisorApi = {
  analyse: (data: { portfolio_id?: number; force_refresh?: boolean }): Promise<RoboAdvisorAnalyseResponse> =>
    api.post('/robo-advisor/analyse', data).then(r => r.data),
  getStatus: (): Promise<RoboAdvisorStatusResponse> =>
    api.get('/robo-advisor/status').then(r => r.data),
  getHistory: (limit = 30, offset = 0): Promise<RoboAdvisorHistoryResponse> =>
    api.get(`/robo-advisor/history?limit=${limit}&offset=${offset}`).then(r => r.data),
  updatePreferences: (data: RoboAdvisorPreferencesUpdate): Promise<RoboAdvisorProfile> =>
    api.patch('/robo-advisor/preferences', data).then(r => r.data),
  rebalance: (portfolioId: number): Promise<RoboAdvisorAnalyseResponse> =>
    api.post('/robo-advisor/rebalance', { portfolio_id: portfolioId }).then(r => r.data),
};

// RL Lab (Phase 3)
export const rlLabApi = {
  create: (data: RLModelCreateRequest): Promise<RLModelCreateResponse> =>
    api.post('/rl/models', data).then(r => r.data),
  list: (): Promise<RLModel[]> =>
    api.get('/rl/models').then(r => r.data),
  get: (id: number): Promise<RLModel> =>
    api.get(`/rl/models/${id}`).then(r => r.data),
  getStatus: (id: number): Promise<RLModelStatusResponse> =>
    api.get(`/rl/models/${id}/status`).then(r => r.data),
  deploy: (id: number): Promise<RLDeployResponse> =>
    api.post(`/rl/models/${id}/deploy`).then(r => r.data),
  predict: (id: number): Promise<RLPredictResponse> =>
    api.post(`/rl/models/${id}/predict`).then(r => r.data),
  delete: (id: number): Promise<{ detail: string; id: number }> =>
    api.delete(`/rl/models/${id}`).then(r => r.data),
};
