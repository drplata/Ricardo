// =============================================================================
// API Response Types — mirrors backend Pydantic schemas (src/api/schemas/)
// =============================================================================

// ── Enums ───────────────────────────────────────────────────────────────────

export type OrderSide = "buy" | "sell";
export type OrderType = "market" | "limit" | "stop" | "stop_limit";
export type TimeInForce = "day" | "gtc" | "ioc" | "fok";
export type AnalysisType = "fundamental" | "technical" | "sentiment" | "comprehensive";
export type RiskLevel = "conservative" | "moderate" | "aggressive";
export type SubscriptionTier = "free" | "basic" | "premium" | "professional";

// ── Auth ────────────────────────────────────────────────────────────────────

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token?: string;
  user?: UserResponse;
}

export interface UserResponse {
  id: number;
  username: string;
  email: string;
  role: string;
  subscription_tier: string | null;
  is_active: boolean;
  created_at: string;
  last_login: string | null;
}

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  role: string | null;
  is_admin: boolean;
  is_super_admin: boolean;
  first_name: string | null;
  last_name: string | null;
  jurisdiction: string;
  country_code: string | null;
  trading_mode: string;
  totp_enabled: boolean;
  risk_tolerance: string;
  investment_goal: string;
  esg_preference: boolean | null;
  created_at: string | null;
}

export interface TradingModeResponse {
  mode: string;
  confirmed_at: unknown;
  is_live: boolean;
  display: Record<string, unknown>;
}

export interface TradingModeSwitch {
  message: string;
  mode: string;
  confirmed_at: string | null;
}

export interface JurisdictionUpdate {
  message: string;
  jurisdiction: string;
  country_code: string;
  features: Record<string, unknown>;
}

export interface JurisdictionFeatures {
  jurisdiction: string;
  features: Record<string, boolean>;
  disclaimer: string;
}

// ── Jurisdiction / Compliance ────────────────────────────────────────────

export type JurisdictionCode =
  | "us"
  | "uk"
  | "eu"
  | "ca"
  | "au"
  | "ch"
  | "sg"
  | "hk"
  | "other";

export type FeatureFlagName =
  | "live_trading"
  | "paper_trading"
  | "fractional_shares"
  | "options_trading"
  | "margin_trading"
  | "crypto_trading"
  | "tax_lot_optimization"
  | "tax_loss_harvesting"
  | "ai_recommendations"
  | "portfolio_optimization"
  | "retirement_planning"
  | "esg_screening"
  | "dividend_reinvestment"
  | "auto_rebalancing"
  | "export_reports";

export interface ComplianceDisclaimers {
  general_risk: string;
  ai_disclaimer: string;
  investment_risk: string;
  tax_disclaimer: string;
  past_performance: string;
  not_financial_advice: string;
  regulatory_notice: string;
}

export interface ComplianceFeaturesResponse {
  jurisdiction: string;
  enabled: FeatureFlagName[];
  disabled: FeatureFlagName[];
}

export interface ComplianceDisclaimersResponse {
  jurisdiction: string;
  disclaimers: string[];
  ai_disclaimer: string;
  investment_risk: string;
  regulatory_notice: string;
  /** Keyed dict of all disclaimer texts — used by JurisdictionContext. */
  disclaimer_texts: ComplianceDisclaimers;
}

// ── i18n ────────────────────────────────────────────────────────────────────

export interface LocaleInfo {
  code: string;
  label: string;
  total_keys: number;
  db_overrides: number;
  coverage_pct: number;
}

export interface LocaleListResponse {
  locales: LocaleInfo[];
  reference_locale: string;
  reference_key_count: number;
}

export interface TranslationsResponse {
  locale: string;
  translations: Record<string, unknown>;
  key_count: number;
}

export interface TranslationCoverageLocale extends LocaleInfo {
  missing_count: number;
  unreviewed_count: number;
  missing_keys: string[];
}

export interface TranslationCoverageResponse {
  locales: TranslationCoverageLocale[];
  reference_locale: string;
  reference_key_count: number;
}

export interface TranslationUpdateRequest {
  translations: Record<string, string>;
  is_reviewed?: boolean;
}

export interface TranslationUpdateResponse {
  locale: string;
  updated: number;
  created: number;
  total_submitted: number;
}

export interface MessageResponse {
  message: string;
  brokerage_name?: string;
}

// ── Portfolio ───────────────────────────────────────────────────────────────

export interface PortfolioHolding {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_pct: number | null;
  weight: number | null;
}

export interface PortfolioResponse {
  id: number;
  name: string;
  description: string | null;
  total_value: number;
  current_value?: number;
  cash_balance: number;
  invested_value: number;
  total_pnl: number;
  total_pnl_pct: number;
  total_gain_loss?: number;
  total_return?: number;
  capital?: number;
  initial_investment?: number;
  strategy_name?: string;
  is_paper?: boolean;
  holdings: PortfolioHolding[];
  is_active: boolean;
  created_at: string;
  updated_at: string | null;
  target_allocation?: Record<string, number>;
}

export interface PortfolioPosition {
  symbol: string;
  quantity: number;
  entry_price: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
  cost_basis?: number;
  side?: string;
  weight?: number;
}

export interface PositionsResponse {
  positions: PortfolioPosition[];
  count: number;
}

export interface PositionAddedResponse {
  message: string;
  position: Record<string, unknown>;
}

export interface PositionClosedResponse {
  message: string;
  realized_pnl: number;
}

export interface PerformanceResponse {
  portfolio_id: string;
  period: string | null;
  capital: number;
  current_value: number;
  total_return: number;
  total_return_percent: number;
  positions: Array<Record<string, unknown>>;
  generated_at: string | null;
}

export interface RebalanceCheckResponse {
  portfolio_id: number;
  needs_rebalance: boolean;
  max_drift: number;
  total_trade_value: number;
  actions: Array<Record<string, unknown>>;
  analyzed_at: string;
}

export interface PortfolioRiskMetrics {
  risk_score?: number;
  recommendation?: string;
  var_95?: number;
  parametric_var_95?: number;
  cvar_95?: number;
  max_drawdown?: number;
  avg_drawdown?: number;
  portfolio_volatility?: number;
  portfolio_beta?: number;
  sharpe_ratio?: number;
  sortino_ratio?: number;
  treynor_ratio?: number;
  calmar_ratio?: number;
  r_squared?: number;
  recovery_time_days?: number;
}

export interface PortfolioAnalysisResponse {
  portfolio_id: string;
  analysis: Record<string, unknown> | null;
  risk_metrics?: PortfolioRiskMetrics;
  stress_tests?: Record<string, { impact?: number; description?: string; [k: string]: unknown }>;
  message: string | null;
  credits_used: number;
}

// ── Portfolio Comparison ────────────────────────────────────────────────────

export interface ComparisonHolding {
  symbol: string;
  weight: number;
  market_value: number;
  pnl_percent: number;
}

export interface ComparisonPortfolio {
  portfolio_id: number;
  name: string;
  capital: number;
  current_value: number;
  total_return: number;
  total_return_percent: number;
  holdings_count: number;
  top_holding_weight: number;
  risk_tolerance: string | null;
  holdings: ComparisonHolding[];
  created_at: string | null;
}

export interface ComparisonOverlap {
  portfolio_a: number;
  portfolio_b: number;
  shared_symbols: string[];
  shared_count: number;
  jaccard_similarity: number;
}

export interface ComparisonAggregate {
  total_capital: number;
  total_value: number;
  unique_symbols: number;
  avg_return_percent: number;
}

export interface PortfolioComparisonResponse {
  portfolios: ComparisonPortfolio[];
  overlap: ComparisonOverlap[];
  aggregate: ComparisonAggregate;
  generated_at: string;
}

// ── Market Movers ───────────────────────────────────────────────────────────

export interface MarketMover {
  symbol: string;
  name: string;
  price: number;
  change: number;
  changesPercentage: number;
}

export interface MarketMoversResponse {
  gainers: MarketMover[];
  losers: MarketMover[];
  actives: MarketMover[];
}

export interface SectorPerformanceItem {
  sector: string;
  changesPercentage: number;
}

export interface SectorPerformanceResponse {
  sectors: SectorPerformanceItem[];
  count: number;
}

// ── Sector Heatmap ──────────────────────────────────────────────────────────

export interface HeatmapStock {
  symbol: string;
  name: string;
  sector: string;
  marketCap: number;
  price: number;
  change: number;
  changesPercentage: number;
}

export interface HeatmapSector {
  name: string;
  changesPercentage: number;
  marketCap: number;
  stockCount: number;
  stocks: HeatmapStock[];
}

export interface HeatmapResponse {
  index: string;
  sectors: HeatmapSector[];
  totalMarketCap: number;
  stockCount: number;
  sectorCount: number;
}

// ── Financial Calendars ─────────────────────────────────────────────────────

export interface EarningsCalendarEntry {
  date: string;
  symbol: string;
  eps: number;
  epsEstimated: number;
  revenue: number;
  revenueEstimated: number;
  time: string;
  fiscalDateEnding: string;
}

export interface EarningsCalendarResponse {
  earnings: EarningsCalendarEntry[];
  count: number;
}

export interface DividendCalendarEntry {
  date: string;
  symbol: string;
  label: string;
  dividend: number;
  adjDividend: number;
  recordDate: string;
  paymentDate: string;
  declarationDate: string;
}

export interface DividendCalendarResponse {
  dividends: DividendCalendarEntry[];
  count: number;
}

export interface IPOCalendarEntry {
  date: string;
  company: string;
  symbol: string;
  exchange: string;
  actions: string;
  priceRange: string;
  shares: number;
  marketCap: number;
}

export interface IPOCalendarResponse {
  ipos: IPOCalendarEntry[];
  count: number;
}

export interface EconomicCalendarEntry {
  date: string;
  event: string;
  country: string;
  actual: number | null;
  previous: number | null;
  consensus: number | null;
  impact: string;
}

export interface EconomicCalendarResponse {
  events: EconomicCalendarEntry[];
  count: number;
}

// ── Stock Comparison ────────────────────────────────────────────────────────

export interface CompareStockProfile {
  symbol: string;
  companyName: string;
  sector: string;
  industry: string;
  country: string;
  exchange: string;
  mktCap: number;
  price: number;
  beta: number;
  volAvg: number;
  description: string;
  image: string;
}

export interface CompareStockMetrics {
  peRatio: number;
  pbRatio: number;
  debtToEquity: number;
  currentRatio: number;
  roe: number;
  dividendYield: number;
  revenuePerShare: number;
  netIncomePerShare: number;
  freeCashFlowPerShare: number;
  earningsYield: number;
  evToEBITDA: number;
  priceToSalesRatio: number;
  marketCap: number;
  period: string;
}

export interface CompareStockPricePoint {
  date: string;
  close: number;
  normalised: number;
  volume: number;
}

export interface CompareStock {
  symbol: string;
  profile: CompareStockProfile;
  metrics: CompareStockMetrics;
  prices: CompareStockPricePoint[];
  periodReturn: number;
}

export interface StockCompareResponse {
  symbols: string[];
  period: string;
  from_date: string;
  to_date: string;
  stocks: CompareStock[];
  count: number;
}

// ── Market Data ─────────────────────────────────────────────────────────────

export interface MarketIndex {
  price?: number;
  change?: number;
  change_percent?: number;
  name?: string;
}

export interface MarketOverviewResponse {
  timestamp: string;
  market_status: string;
  indices: Record<string, MarketIndex>;
  sectors: Record<string, { performance?: number; change?: number; [k: string]: unknown }>;
}

export interface MarketStatusResponse {
  is_open: boolean;
  current_time: string;
  regular_hours: { open: string; close: string };
  extended_hours: { open: string; close: string };
  next_open: string | null;
}

export interface PlatformStatsResponse {
  strategies_count: number;
  options_strategies: number;
  valuation_models: number;
  tradable_assets: number | null;
}

export interface StockDetailResponse {
  symbol: string;
  name: string;
  exchange: string | null;
  sector: string | null;
  industry: string | null;
  price: Record<string, unknown>;
  volume: Record<string, unknown>;
  fundamentals: Record<string, unknown>;
  timestamp: string;
}

export interface StockQuoteResponse {
  symbol: string;
  price: number;
  change: number;
  change_percent: number;
  volume: number;
  timestamp: string;
  fallback?: boolean;
}

export interface StockHistoryResponse {
  symbol: string;
  interval: string;
  data: Array<Record<string, unknown>>;
  prices?: Array<Record<string, unknown>>;
  timestamp: string;
}

export interface MarketNewsResponse {
  news?: Array<Record<string, unknown>>;
  articles?: Array<Record<string, unknown>>;
  count?: number;
  timestamp?: string;
  credits_used?: number;
}

export interface StockNewsResponse extends MarketNewsResponse {
  symbol: string;
}

export interface SearchResultItem {
  type: "ticker" | "strategy" | "page";
  title: string;
  subtitle: string | null;
  href: string;
  icon: string | null;
}

/** Global search response — GET /api/v1/search (tickers + strategies + pages) */
export interface SearchResponse {
  query: string;
  tickers: SearchResultItem[];
  strategies: SearchResultItem[];
  pages: SearchResultItem[];
}

/** Ticker-only search response — GET /api/v1/market/search */
export interface TickerSearchResponse {
  query: string;
  results: Array<{ symbol: string; name: string; exchange?: string }>;
  count: number;
  credits_used?: number;
}

export interface QuoteResponse {
  symbol: string;
  price: number | null;
  change: number | null;
  change_percent: number | null;
  volume: number | null;
  high: number | null;
  low: number | null;
  open: number | null;
  previous_close: number | null;
  timestamp: string | null;
  credits_used: number;
  [key: string]: string | number | null | undefined;
}

// ── Analysis ────────────────────────────────────────────────────────────────

/** User-configurable WACC inputs sent with analysis requests. */
export interface WACCInput {
  /** Direct WACC as a decimal (e.g. 0.10 for 10 %). Overrides component inputs. */
  wacc_override?: number | null;
  /** Risk-free rate (e.g. 0.04 for 4 %) */
  risk_free_rate?: number | null;
  /** Equity beta */
  beta?: number | null;
  /** Equity risk premium (e.g. 0.05 for 5 %) */
  equity_risk_premium?: number | null;
  /** Pre-tax cost of debt */
  cost_of_debt?: number | null;
  /** Corporate tax rate */
  tax_rate?: number | null;
  /** D / (D + E) weight, 0 – 1 */
  debt_ratio?: number | null;
}

/** Breakdown of WACC computation returned by the server. */
export interface WACCBreakdown {
  risk_free_rate: number;
  beta: number;
  equity_risk_premium: number;
  cost_of_equity: number;
  cost_of_debt: number;
  tax_rate: number;
  debt_ratio: number;
  equity_ratio: number;
  computed_wacc: number;
}

export interface FundamentalAnalysisData {
  pe_ratio?: number;
  revenue_growth?: number;
  profit_margin?: number;
  debt_to_equity?: number;
  summary?: string;
  strengths?: string[];
  risks?: string[];
  recommendation?: string;
  score?: number;
  [key: string]: unknown;
}

export interface FundamentalAnalysisResponse {
  symbol: string;
  analysis: FundamentalAnalysisData;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
  dcf_valuation: Record<string, unknown> | null;
  wacc_used?: number;
  wacc_breakdown?: WACCBreakdown | null;
}

export interface TechnicalAnalysisResponse {
  symbol: string;
  analysis: Record<string, unknown> | null;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
}

export interface SentimentAnalysisResponse {
  symbol: string;
  sentiment: Record<string, unknown> | null;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
}

export interface DeepAnalysisResponse {
  symbol: string;
  action: string;
  overall_confidence?: number;
  overall_score?: number;
  target_price?: number | null;
  stop_loss_price?: number | null;
  from_cache?: boolean;
  analysis_duration_ms?: number;
  analysis?: Record<string, unknown>;
  disclaimer?: string;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
  wacc_used?: number;
  wacc_breakdown?: WACCBreakdown | null;
  [key: string]: string | number | boolean | null | undefined | Record<string, unknown> | WACCBreakdown;
}

export interface CommitteeResponse {
  symbol: string;
  recommendation?: string;
  confidence?: number;
  agent_opinions?: Record<string, { action?: string; confidence?: number; reasoning?: string; weight?: number }>;
  debate?: Array<{ agent?: string; statement?: string; round?: number } | string>;
  key_factors?: Array<string | NewsKeyFactor>;
  risks?: string[];
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
}

export interface FullAnalysisResponse {
  symbol: string;
  action: string;
  confidence?: number;
  overall_confidence?: number;
  overall_score?: number;
  reasoning?: string;
  target_price?: number | null;
  stop_loss_price?: number | null;
  from_cache?: boolean;
  analysis_duration_ms?: number;
  analysis?: Record<string, unknown>;
  disclaimer?: string;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
}

export interface ComparisonResponse {
  symbols: string[];
  comparison: Record<string, unknown>;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
}

export interface ExplainResponse {
  concept: string | null;
  explanation: string | null;
  simple_explanation?: string | null;
  category?: string | null;
  from_cache?: boolean;
  ai_source?: string | null;
  credits_used: number;
  cached: boolean;
}

export interface PopularConceptsResponse {
  concepts: Array<Record<string, unknown>>;
  count: number;
}

export interface ScreenerResponse {
  results: Array<Record<string, unknown>> | null;
  count: number | null;
  credits_used: number;
  credits_remaining: number | null;
  timestamp: string | null;
  message: string | null;
}

// ── Strategy ────────────────────────────────────────────────────────────────

export interface StrategyResponse {
  id: number;
  strategy_id?: number;
  name: string;
  slug?: string;
  description: string | null;
  detailed_description?: string;
  category: string | null;
  sub_category?: string;
  risk_level: string | null;
  risk_profile?: string;
  type?: string;
  min_investment: number;
  minimum_capital?: number;
  matching_stocks_count: number | null;
  avg_return_1y: number | null;
  is_public: boolean;
  is_active?: boolean;
  created_at: string;
  universe_name?: string;
  time_horizon?: string;
  expected_annual_return?: number;
  expected_volatility?: number;
  expected_sharpe_ratio?: number;
  expected_max_drawdown?: number;
  best_market_condition?: string;
  suitable_for_beginners?: boolean;
  requires_active_management?: boolean;
  author?: string;
  source?: string;
  region?: string;
}

export interface StrategyCategoriesResponse {
  categories: Array<Record<string, unknown>>;
}

/** Recommendation returned by POST /strategies/recommendations */
export interface StrategyRecommendation {
  strategy_id: number;
  name: string;
  slug: string;
  category: string;
  risk_level: string;
  time_horizon: string;
  suitability_score: number;
  match_reasons: string[];
  expected_return: number;
  dynamic_expected_return: number | null;
  expected_volatility: number;
  expected_sharpe: number;
  description: string;
  aligned_stocks_count: number;
  top_aligned_tickers: string[];
}

/** Full response from POST /strategies/recommendations */
export interface StrategyRecommendationsResponse {
  recommendations: StrategyRecommendation[];
  total: number;
  market_regime: Record<string, unknown>;
  suitability_warnings: string[];
  parameters: Record<string, unknown>;
  credits_used: number;
  credits_remaining: number;
}

export interface StrategySubscriptionsResponse {
  preferences: unknown;
  subscriptions: unknown[];
  count: number;
  note: string | null;
}

export interface StrategySubscribeResponse {
  message: string;
  strategy_id: string;
  strategy_name: string;
  capital_requested: number;
  note: string | null;
}

export interface BacktestPosition {
  ticker: string;
  shares: number;
  weight: number;
  entry_price: number;
  current_price: number;
  current_value: number;
  gain_pct: number;
}

export interface BacktestTrade {
  ticker: string;
  entry_date: string;
  exit_date: string;
  entry_price: number;
  exit_price: number;
  shares: number;
  pnl: number;
  pnl_percent: number;
  side: string;
}

export interface BacktestPeriodReturn {
  period: string;
  return_pct: number;
}

export interface BacktestResponse {
  strategy_id: string;
  strategy_name: string;
  mode: string;
  weighting: string;
  period: { start: string; end: string; days: number };
  initial_capital: number;
  results: {
    final_value: number;
    total_return: number;
    total_return_percent: number;
    annualized_return: number;
    sharpe_ratio: number;
    sortino_ratio: number;
    calmar_ratio: number;
    max_drawdown: number;
    volatility: number;
    downside_volatility: number;
    // Risk metrics (as percentages)
    var_95: number;
    cvar_95: number;
    parametric_var_95: number;
    parametric_var_99: number;
    // Drawdown detail
    avg_drawdown: number;
    recovery_time_days: number;
    // Trading stats
    profit_factor: number;
    avg_holding_period: number;
    win_rate: number | null;
    trade_count: number | null;
  };
  benchmark_comparison: {
    benchmark: string;
    benchmark_return: number | null;
    alpha: number | null;
    beta: number | null;
    r_squared: number;
    treynor_ratio: number | null;
    information_ratio: number | null;
  };
  equity_curve: Array<{ date: string; value: number }>;
  benchmark_curve?: Array<{ date: string; value: number }>;
  monthly_returns?: BacktestPeriodReturn[];
  yearly_returns?: BacktestPeriodReturn[];
  positions?: BacktestPosition[] | null;
  idle_cash?: number | null;
  trades?: BacktestTrade[] | null;
  credits_used: number;
  credits_remaining: number;
  disclaimer: string;
}

export interface AlignedStocksResponse {
  stocks: Array<Record<string, unknown>>;
  aligned_stocks?: Array<Record<string, unknown>>;
  count: number;
  strategy_id: string;
}

// ── Risk Preview ────────────────────────────────────────────────────────────

export interface RiskPreviewMetrics {
  portfolio_volatility?: number;
  portfolio_beta?: number;
  sharpe_ratio?: number;
  sortino_ratio?: number;
  max_drawdown?: number;
  var_95?: number;
  cvar_95?: number;
  calmar_ratio?: number;
  r_squared?: number;
}

export interface RiskPreviewResponse {
  risk_score: number;
  risk_label: string;
  recommendation: string;
  diversification_score: number;
  concentration_warnings: string[];
  metrics: RiskPreviewMetrics;
  stress_tests: Record<string, number>;
  position_count: number;
  strategy_name: string | null;
}

// ── Custom Strategy ─────────────────────────────────────────────────────────

export interface KpiSelection {
  kpi_name?: string;
  operator?: string;
  threshold_value?: number;
  [key: string]: unknown;
}

export interface CustomStrategyResponse {
  id: number;
  name: string;
  description: string | null;
  risk_level: number;
  time_horizon: string;
  investment_category: string;
  kpi_selections: KpiSelection[];
  is_published: boolean;
  created_at: string;
  slug?: string;
  used_count?: number;
  author_username?: string;
  // Phase L community fields
  published_at?: string | null;
  copied_from_id?: number | null;
  view_count?: number;
  copy_count?: number;
  avg_rating?: number | null;
  rating_count?: number;
}

export interface StrategyRating {
  id: number;
  strategy_id: number;
  user_id: number;
  username: string;
  stars: number;
  review_text: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface LeaderboardEntry extends CustomStrategyResponse {
  rank: number;
  period: string;
  return_pct: number | null;
  sharpe_ratio: number | null;
  max_drawdown_pct: number | null;
}

export interface CreatorProfile {
  username: string;
  member_since: string | null;
  strategy_count: number;
  total_copies: number;
  total_views: number;
  avg_rating: number | null;
  strategies: CustomStrategyResponse[];
}

export interface StrategyPerformance {
  strategy_id: number;
  period: string;
  snapshots: Array<{
    date: string;
    cumulative_return_pct: number;
    daily_return_pct: number | null;
    portfolio_value: number | null;
  }>;
  total_return_pct: number | null;
  sharpe_ratio: number | null;
  max_drawdown_pct: number | null;
}

// ── Preview Backtest & Fork ────────────────────────────────────────────────

export interface PreviewBacktestRequest {
  name: string;
  investment_category: string;
  tickers?: string[];
  kpi_selections?: Array<{
    kpi_id: number;
    operator: string;
    threshold_value: number;
    threshold_value_upper?: number;
    priority: number;
  }>;
  start_date?: string;
  end_date?: string;
  initial_capital?: number;
  benchmark?: string;
  mode?: string;
  weighting?: string;
}

export interface PreviewBacktestResponse {
  strategy_name: string;
  category: string;
  period: { start: string; end: string; days: number };
  initial_capital: number;
  results: BacktestResponse["results"] & {
    final_value?: number;
    total_return?: number;
    total_return_percent?: number;
    annualized_return?: number;
    sharpe_ratio?: number;
    max_drawdown?: number;
    volatility?: number;
  };
  equity_curve?: Array<{ date: string; value: number }>;
  benchmark_comparison?: Record<string, unknown>;
  error?: string;
}

export interface ForkStrategyResponse {
  message: string;
  strategy: CustomStrategyResponse;
  source_name: string;
  kpis_copied: number;
}

export interface DRIPConfig {
  id?: number;
  portfolio_id: number;
  is_enabled: boolean;
  mode: "same_position" | "strategy_allocation";
  created_at?: string;
}

export interface DividendEventResponse {
  id: number;
  ticker: string;
  amount: number;
  shares_held: number | null;
  ex_date: string | null;
  pay_date: string | null;
  reinvested: boolean;
  detected_at: string | null;
}

export interface RecurringInvestmentResponse {
  id: number;
  portfolio_id: number;
  strategy_id: number | null;
  amount: number;
  frequency: "weekly" | "biweekly" | "monthly";
  is_active: boolean;
  next_execution_date: string | null;
  last_executed_at: string | null;
  total_invested: number;
  execution_count: number;
  created_at: string;
}

// ── ESG ─────────────────────────────────────────────────────────────────

export interface ESGScore {
  symbol: string;
  environment_score: number | null;
  social_score: number | null;
  governance_score: number | null;
  total_score: number | null;
  esg_risk_rating: string | null;
  industry: string | null;
  fetched_at: string;
}

export interface ESGBatchResponse {
  scores: Record<string, ESGScore>;
  found: number;
  requested: number;
}

export interface ESGScreenResponse {
  symbols: string[];
  passed: number;
  total: number;
}

// ── KPIs ────────────────────────────────────────────────────────────────

export interface KPIResponse {
  id: number;
  name: string;
  key?: string;
  category: string;
  description: string;
  unit: string | null;
  default_operator?: string;
  default_threshold?: number;
  min_value?: number | null;
  max_value?: number | null;
}

// ── Trading ─────────────────────────────────────────────────────────────────

export interface OrderResponse {
  order_id: string;
  ticker: string;
  side: OrderSide;
  quantity: number;
  order_type: OrderType;
  status: string;
  submitted_at: string;
  filled_qty: number | null;
  filled_avg_price: number | null;
}

export interface ExecutedOrderResponse {
  order_id: string;
  broker_order_id: string | null;
  symbol: string;
  side: string;
  quantity: number;
  order_type: string;
  status: string;
  is_paper: boolean;
  filled_quantity: number;
  filled_price: number | null;
  credits_used: number;
}

export interface OrderDetailResponse {
  id: string;
  broker_order_id: string | null;
  symbol: string;
  side: string;
  order_type: string;
  quantity: number;
  limit_price: number | null;
  stop_price: number | null;
  time_in_force: string | null;
  status: string;
  is_paper: boolean;
  extended_hours: boolean | null;
  filled_quantity: number;
  filled_price: number | null;
  created_at: string | null;
  executed_at: string | null;
  client_order_id: string | null;
}

export interface CancelOrderResponse {
  message: string;
  order_id: string;
  status: string;
}

export interface TradingPositionsResponse {
  positions: Array<Record<string, unknown>>;
  count: number;
}

export interface PaperPosition {
  symbol: string;
  quantity: number;
  average_price: number;
  market_value: number;
}

export interface PaperPositionsResponse {
  positions: PaperPosition[];
  total_value: number;
}

export interface TradingAccountResponse {
  buying_power: number;
  cash: number;
  portfolio_value: number;
  is_paper: boolean;
}

// ── Billing ─────────────────────────────────────────────────────────────────

export interface BillingTier {
  id: string;
  name: string;
  description?: string;
  monthly_price: number;
  yearly_price?: number;
  annual_price?: number;
  monthly_credits?: number;
  credits_per_month?: number;
  features?: string[];
  popular?: boolean;
  live_trading_enabled?: boolean;
}

export interface BillingTiersResponse {
  tiers: BillingTier[];
}

export interface SubscriptionActionResponse {
  message: string | null;
  status: string | null;
  checkout_url: string | null;
  subscription_id: string | null;
  effective_date: string | null;
}

export interface CreditPurchaseResponse {
  client_secret: string | null;
  checkout_url?: string | null;
  credits: number | null;
  price: number | null;
}

export interface CreditCostsResponse {
  categories: Record<string, unknown>;
  category_info: Record<string, unknown> | null;
}

export interface UsageItem {
  date: string;
  action: string;
  credits: number;
}

export interface UsageResponse {
  usage: UsageItem[];
  total_credits_used?: number;
}

export interface BillingInvoice {
  id: string;
  date: number | string | null;
  description: string;
  status: string;
  amount: number;
  pdf_url?: string;
}

export interface InvoicesResponse {
  invoices: BillingInvoice[];
  count: number;
}

export interface SubscriptionResponse {
  tier: string | { id: string; name: string; monthly_price: number; [key: string]: unknown };
  status: string;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  checkout_url?: string;
  subscription_id?: string;
  message?: string;
  has_subscription?: boolean;
}

export interface CreditsResponse {
  balance: number;
  lifetime_purchased: number;
  lifetime_consumed: number;
  lifetime_bonus: number;
  is_low_balance: boolean;
  monthly_allowance?: number;
  used_this_month?: number;
}

// ── Watchlist ───────────────────────────────────────────────────────────────

export interface WatchlistItem {
  symbol: string;
  notes: string | null;
  target_price_high: number | null;
  target_price_low: number | null;
  auto_alert: boolean;
  added_at: string;
  current_price?: number;
  change_percent?: number;
}

export interface WatchlistListResponse {
  items: WatchlistItem[];
  count: number;
}

export interface WatchlistCheckResponse {
  symbol: string;
  in_watchlist: boolean;
}

// ── Options ─────────────────────────────────────────────────────────────────

export interface OptionPriceResponse {
  option_price?: number;
  theoretical_price?: number;
  intrinsic_value?: number;
  time_value?: number;
  greeks: {
    delta: number;
    gamma: number;
    theta: number;
    vega: number;
    rho: number;
  };
}

export interface ImpliedVolatilityResponse {
  implied_volatility: number;
  confidence_interval?: { low: number; high: number };
}

export interface OptionStrategyResponse {
  legs: Array<Record<string, unknown>>;
  max_profit: number | null;
  max_loss: number | null;
  breakeven: number[];
}

export interface OptionStrategyAnalysis extends OptionStrategyResponse {
  payoff_chart: Array<{ price: number; pnl: number }>;
  cost?: number;
  risk_reward_ratio?: number;
  breakeven_points?: number[];
}

export interface OptionRecommendation {
  strategy: string;
  description: string;
  risk_level: string;
}

export interface OptionStrategyInfo {
  name: string;
  description: string;
  legs: number;
  risk_profile: string;
  type?: string;
  outlook?: string;
  risk?: string;
  reward?: string;
}

export interface GreeksExplainResponse {
  delta?: string;
  gamma?: string;
  theta?: string;
  vega?: string;
  rho?: string;
  greeks?: Array<{
    name: string;
    symbol: string;
    description: string;
    range: string;
  }>;
}

// ── Crypto ──────────────────────────────────────────────────────────────────

export interface CryptoAsset {
  symbol: string;
  name: string;
  price?: number;
  price_usd?: number;
  change_24h?: number;
  change_7d?: number;
  market_cap?: number;
  volume_24h?: number;
}

export interface CryptoMarketOverview {
  total_market_cap?: number;
  total_volume?: number;
  total_volume_24h?: number;
  btc_dominance?: number;
  eth_dominance?: number;
  top_gainers?: CryptoAsset[];
  top_losers?: CryptoAsset[];
}

export interface CryptoOnChainResponse {
  symbol: string;
  metrics: Record<string, unknown>;
}

export interface CryptoRecommendation {
  symbol: string;
  name: string;
  allocation_percent: number;
  amount_usd: number;
  quantity: number;
  current_price: number;
  /** @deprecated Use allocation_percent — kept for backwards compat */
  allocation?: number;
  rationale?: string;
}

export interface CryptoRecommendationsResponse {
  risk_tolerance: string;
  investment_amount: number;
  recommendations: CryptoRecommendation[];
  notes: string[];
}

export interface CryptoCategory {
  id?: string;
  name: string;
  description?: string;
  assets?: string[];
}

export interface CryptoEducationContent {
  title: string;
  content: string;
  category: string;
}

// ── Tax Harvesting ──────────────────────────────────────────────────────────

export interface TaxOpportunity {
  symbol: string;
  lot_id: string;
  unrealized_loss: number;
  tax_savings: number;
  recommendation: string;
}

export interface TaxHarvestRecord {
  id: string;
  symbol: string;
  loss_amount: number;
  sale_date: string;
}

export interface WashSaleCheckResponse {
  is_wash_sale: boolean;
  window_start: string | null;
  window_end: string | null;
}

export interface WashSaleEvent {
  symbol: string;
  is_active: boolean;
  loss_amount?: number;
  sale_date?: string;
  window_end?: string;
  [key: string]: unknown;
}

export interface WashSaleCalendarResponse {
  events: WashSaleEvent[];
  active_count?: number;
}

export interface YearEndStrategyResponse {
  recommendations: Array<Record<string, unknown>>;
  total_potential_savings: number;
}

export interface ReplacementSecurityResponse {
  symbol: string;
  name: string;
  correlation: number;
}

export interface TaxRuleResponse {
  name?: string;
  description?: string;
  wash_sale_rule?: { description?: string; total_window?: number; [key: string]: unknown };
  annual_limits?: { loss_against_gains?: string; loss_against_income?: string; carryforward?: string; [key: string]: unknown };
  capital_gains_rates_2024?: Record<string, string>;
  best_practices?: string[];
  [key: string]: unknown;
}

// ── Reports ─────────────────────────────────────────────────────────────────

export interface ReportResult {
  report_id: string;
  status: string;
  data?: Record<string, unknown>;
}

export interface ReportSummary {
  id: string;
  job_id?: string;
  report_type: string;
  format?: string;
  created_at: string;
  completed_at?: string;
  file_size?: number;
  error?: string;
  status: string;
}

export interface ReportType {
  id?: string;
  name: string;
  description: string;
}

// ── Broker ──────────────────────────────────────────────────────────────────

export interface BrokerConnectResponse {
  redirect_url?: string;
  authorization_id?: string;
  provider?: string;
  message?: string;
}

export interface BrokerConnection {
  id: number;
  provider: string;
  brokerage_name?: string;
  status: string;
  connection_status?: string;
  created_at: string;
  last_sync_at?: string;
  error_message?: string;
  is_active?: boolean;
}

export interface BrokerAccountResponse {
  buying_power: number;
  cash: number;
  portfolio_value: number;
  equity: number;
  is_paper: boolean;
  adapter?: string;
}

export interface BrokerPosition {
  symbol: string;
  quantity: number;
  market_value: number;
  cost_basis: number;
  unrealized_pnl: number;
}

export interface OrderImpactResponse {
  estimated_total: number;
  fees: number;
  trade_id: string;
  warnings: string[];
}

export interface BrokerOrderResponse {
  order_id: string;
  symbol: string;
  side: string;
  order_type?: string;
  quantity: number;
  qty?: number;
  filled_qty?: number;
  filled_price?: number;
  status: string;
  submitted_at?: string;
}

export interface BrokerHealthResponse {
  status: string;
  providers: Record<string, unknown>;
  active_adapter?: string;
  paper_trading_available?: boolean;
  live_trading_enabled?: boolean;
  has_live_connection?: boolean;
}

export interface BrokerProvider {
  name: string;
  display_name: string;
  supported: boolean;
}

export interface SyncResult {
  synced_count: number;
  message: string;
  positions_synced?: number;
  positions_added?: number;
  positions_removed?: number;
}

export interface SyncedPosition {
  id: number;
  symbol: string;
  symbol_type?: string;
  quantity: number;
  market_value: number;
  avg_cost?: number;
  is_tracked?: boolean;
}

export interface RebalancePrefsResponse {
  mode: string;
  frequency: string;
  drift_threshold: number;
  unsuitable_action?: string;
  event_triggers?: { news_signals: boolean; earnings: boolean; sentiment: boolean } & Record<string, boolean>;
  max_trade_size?: number;
  excluded_sectors?: string[];
  is_active?: boolean;
  last_rebalance_at?: string;
}

export interface RebalanceAnalysisResponse {
  portfolio_id: number;
  needs_rebalance: boolean;
  max_drift?: number;
  total_trade_value?: number;
  actions: Array<Record<string, unknown>>;
  orders?: Array<Record<string, unknown>>;
  trades?: Array<Record<string, unknown>>;
}

export interface RebalanceHistoryEntry {
  id: number;
  executed_at?: string;
  actions_count?: number;
  status?: string;
  action_type?: string;
  old_ticker?: string;
  new_ticker?: string;
  old_weight?: number;
  new_weight?: number;
  drift_amount?: number;
  trade_value?: number;
  shares_traded?: number;
  trigger_type?: string;
  mode_used?: string;
  created_at?: string;
  reason?: string;
}

// ── Analytics ───────────────────────────────────────────────────────────────

export interface OHLCVResponse {
  data: Array<{
    timestamp?: string;
    date?: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
  }>;
  bars?: Array<{
    timestamp?: string;
    date?: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
  }>;
  symbol: string;
  timeframe: string;
}

export interface IndicatorsResponse {
  data: Record<string, (number | null)[]>;
  indicators?: Record<string, (number | null)[]>;
  symbol: string;
}

export interface SupportResistanceResponse {
  support_levels: number[];
  resistance_levels: number[];
  current_position?: string;
}

export interface ChartStateResponse {
  indicators: string[];
  drawings: Array<Record<string, unknown>>;
  settings: Record<string, unknown>;
}

export interface CompareResponse {
  tickers: string[];
  data: Record<string, number[]>;
  series?: Record<string, { dates: string[]; closes: number[] }>;
  normalized: boolean;
}

// ── News Signals ────────────────────────────────────────────────────────────

export interface NewsArticle {
  title?: string;
  summary?: string;
  url?: string;
  link?: string;
  source?: string;
  published_at?: string;
  sentiment?: string | number | null;
  ai_sentiment?: string;
  ai_confidence?: number;
  relevance_score?: number;
  symbols?: string[];
}

export interface NewsKeyFactor {
  factor: string;
  impact?: "positive" | "negative" | "neutral";
  emoji?: string;
}

export interface NewsSignal {
  ticker: string;
  signal: string;
  confidence: number;
  reasoning?: string;
  key_factors?: Array<string | NewsKeyFactor>;
  analyzed_at?: string;
}

export interface NewsAlert {
  id: number;
  ticker: string;
  alert_type: string;
  created_at: string;
  is_active?: boolean;
  last_triggered_at?: string;
}

// ── Data Export / GDPR ──────────────────────────────────────────────────────

export interface ExportJob {
  job_id: string;
  status: string;
  format: string;
  scope?: string;
  created_at?: string;
  completed_at?: string;
  file_size?: number;
  error?: string;
}

// ── Notifications & Alerts ──────────────────────────────────────────────────

export interface AlertCondition {
  alert_type: string;
  symbol: string | null;
  threshold: number | null;
  comparison?: string;
}

/** Optional parameters for technical indicator-based alerts. */
export interface IndicatorParams {
  period?: number;
  sma_short?: number;
  sma_long?: number;
  bb_window?: number;
  bb_std?: number;
}

export interface UserAlert {
  id?: number;
  alert_id?: string;
  alert_type?: string;
  /** Backend canonical field — preferred over `symbol`. */
  ticker?: string | null;
  symbol?: string | null;
  threshold?: number | null;
  condition?: AlertCondition;
  /** Backend canonical field — preferred over `priority`. */
  delivery?: string;
  /** Backend note field — preferred over `title`. */
  note?: string | null;
  title?: string;
  message?: string;
  message_template?: string;
  priority?: string;
  status: string;
  repeat?: boolean;
  triggered_at?: string;
  triggered_value?: number | null;
  created_at: string;
  updated_at?: string;
}

export interface Notification {
  id: number;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface UnreadCountResponse {
  unread_count: number;
  count?: number;
}

// ── API Keys ────────────────────────────────────────────────────────────────

export interface ApiKeyCreateResponse {
  key_id: string;
  api_key: string;
  name: string;
  scopes: string[];
  expires_at: string | null;
}

export interface ApiKeyInfo {
  key_id: string;
  name: string;
  key_prefix?: string;
  scopes: string[];
  created_at: string;
  expires_at?: string;
  last_used?: string | null;
  last_used_at?: string;
  is_active: boolean;
  usage_count?: number;
}

export interface ApiScope {
  name: string;
  description: string;
}

// ── Admin ───────────────────────────────────────────────────────────────────

export interface AdminUserResponse {
  id: string;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  subscription_tier: string | null;
  created_at: string;
}

export interface SystemStatsResponse {
  total_users: number;
  active_users: number;
  total_portfolios: number;
  users?: { total?: number; active?: number; new_today?: number };
  orders?: { today?: number; total?: number };
}

export interface SystemHealthResponse {
  status: string;
  database: string;
  cache: string;
  components?: Record<string, { status: string }>;
}

export interface AIProviderResponse {
  name: string;
  status: string;
}

export interface AIProviderConfig {
  scope?: string;
  primary_provider: string;
  fallback_provider: string | null;
  fallback_enabled: boolean;
  max_tokens: number;
  temperature: number;
  gemini_model?: string | null;
  claude_model?: string | null;
  grok_model?: string | null;
  updated_at?: string;
}

export interface AIModelOption {
  id: string;
  label: string;
}

export type AIAvailableModels = Record<string, AIModelOption[]>;

export interface AIHealthLog {
  timestamp: string;
  provider: string;
  status: string;
}

export interface AIUsageResponse {
  totals: {
    requests: number;
    successful: number;
    fallbacks: number;
    tokens_used: number;
    estimated_cost_usd: number;
  };
}

export interface DataProviderStatus {
  name: string;
  status: string;
}

export interface AdminAlert {
  id: number;
  title: string;
  message: string;
  severity: string;
  created_by?: string;
  is_active: boolean;
  created_at?: string;
}

export interface FeatureFlag {
  id?: number;
  key: string;
  value: string;
  description?: string;
}

export interface Banner {
  id: number;
  message: string;
  banner_type: string;
  is_active: boolean;
  link_url: string | null;
  link_text: string | null;
}

export interface WebhookStatus {
  name: string;
  status: string;
  last_received: string | null;
}

export interface AuditLog {
  id: number;
  event_type: string;
  category: string;
  severity: string;
  actor_id?: string;
  resource_type?: string;
  resource_id?: string;
  created_at?: string;
}

// ── Cost Dashboard ──────────────────────────────────────────────────────────

export interface CostProviderDetail {
  calls: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
}

export interface CostSummaryResponse {
  period: { start: string; end: string; days: number };
  totals: {
    cost_usd: number;
    calls: number;
    ai_cost_usd: number;
    data_cost_usd: number;
    broker_cost_usd: number;
  };
  by_provider: Record<string, CostProviderDetail>;
}

export interface CostDailyEntry {
  date: string;
  total_cost: number;
  providers: Record<string, { cost_usd: number; calls: number }>;
}

export interface CostDailyResponse {
  period: { start: string; end: string; days: number };
  daily: CostDailyEntry[];
}

export interface CostCallType {
  call_type: string;
  calls: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
}

export interface CostByProviderResponse {
  period: { start: string; end: string; days: number };
  providers: Record<string, {
    total_cost_usd: number;
    total_calls: number;
    call_types: CostCallType[];
  }>;
}

export interface CostVsRevenueResponse {
  period: { start: string; end: string; days: number };
  costs: { total_usd: number };
  revenue: { total_usd: number; mrr_usd: number };
  margin: { net_usd: number; margin_pct: number };
}

// ── Signal Distribution ─────────────────────────────────────────────────────

export interface SignalDistributionList {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  member_count: number;
  created_at: string;
  updated_at: string;
}

export interface SignalDistributionMember {
  id: string;
  name: string;
  whatsapp_number: string;
  email: string | null;
  is_active: boolean;
  snaptrade_connected: boolean;
  created_at: string;
}

export interface SignalSendRecord {
  id: string;
  signal_id: number;
  member_name: string;
  channel: string;
  sent_at: string;
  delivered: boolean | null;
  reply_received: string | null;
  order_placed: boolean;
  order_id: string | null;
}

export interface SignalDeliveryStatus {
  signal_id: number;
  total_sent: number;
  delivered: number;
  replied: number;
  orders_placed: number;
  sends: SignalSendRecord[];
}

// ── Generic / Utility ───────────────────────────────────────────────────────

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface ErrorResponse {
  error: string;
  message: string;
  component: string;
  request_id: string | null;
  timestamp: string;
  details: Record<string, unknown> | null;
}

export interface SpyChartDataPoint {
  date: string;
  value: number;
  ma20?: number;
}

// ── Content API ──────────────────────────────────────────────────────────────

export interface ContentFeature {
  id: string;
  title: string;
  description: string;
  badge: string | null;
  highlights: string[];
}

export interface ContentLandingFeature {
  id: string;
  title: string;
  description: string;
}

export interface ContentFeaturesResponse {
  features: ContentFeature[];
  landing_features: ContentLandingFeature[];
}

export interface ContentFAQItem {
  category?: string;
  question: string;
  answer: string;
}

export interface ContentFAQResponse {
  faqs: ContentFAQItem[];
}

export interface ContentLearnArticle {
  title: string;
  content: string;
  readTime: string;
}

export interface ContentLearnTopic {
  id: string;
  title: string;
  description: string;
  icon: string;
  level: "beginner" | "intermediate" | "advanced";
  articles: ContentLearnArticle[];
}

export interface ContentLearnResponse {
  topics: ContentLearnTopic[];
}

export interface ContentDocEndpoint {
  method: string;
  path: string;
  description: string;
}

export interface ContentDocRateLimit {
  plan: string;
  requests_per_min: number;
  burst: number;
}

export interface ContentDocsResponse {
  endpoints: ContentDocEndpoint[];
  rate_limits: ContentDocRateLimit[];
}

export interface ContentCreditPackage {
  credits: number;
  price: number;
  discount: number;
  popular: boolean;
}

export interface ContentCreditPackagesResponse {
  packages: ContentCreditPackage[];
}

export interface ContentPricingFeature {
  label: string;
  free: boolean | string;
  starter: boolean | string;
  pro: boolean | string;
}

export interface ContentPricingFeaturesResponse {
  features: ContentPricingFeature[];
}

// ── Risk Assessment ──────────────────────────────────────────────────────────

export interface RiskQuestion {
  id: string;
  text: string;
  options: RiskQuestionOption[];
}

export interface RiskQuestionOption {
  label: string;
  value: number;
}

export interface RiskAssessmentResponse {
  risk_score: number;
  risk_level: string;
  profile_description: string;
  recommended_allocation: {
    stocks: number;
    bonds: number;
    alternatives: number;
    cash: number;
  };
  completed_at: string;
}

// ── SDLC Agent Management ────────────────────────────────────────────────────

export interface SDLCAgentSummary {
  agent_name: string;
  token_budget: number;
  has_custom_budget: boolean;
  prompt_version: number;
  total_runs: number;
  successful_runs: number;
  avg_quality_score: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: number;
  last_run_at: string | null;
}

export interface SDLCAgentsResponse {
  agents: SDLCAgentSummary[];
  default_token_budget: number;
}

export interface SDLCTaskRunSummary {
  id: number;
  run_id: string;
  trigger_source: string | null;
  task_description: string;
  deploy_decision: string | null;
  git_branch: string | null;
  total_tokens_used: number | null;
  total_cost_usd: number;
  error_message: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface SDLCAgentRunDetail {
  id: number;
  agent_name: string;
  model_used: string;
  invocation_number: number;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_usd: number;
  success: boolean;
  error_message: string;
  self_assessment: {
    quality_score?: number;
    goal_achieved?: boolean;
    improvements?: string[];
    missed_edge_cases?: string[];
  } | null;
  tools_called: string[];
  memories_injected: number[];
  started_at: string | null;
  completed_at: string | null;
}

export interface SDLCTaskRunDetail {
  run_id: string;
  trigger_source: string | null;
  task_description: string | null;
  opus_plan: Record<string, unknown> | null;
  deploy_decision: string | null;
  git_branch: string | null;
  git_commit_sha: string | null;
  total_tokens_used: number | null;
  total_cost_usd: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  agent_runs: SDLCAgentRunDetail[];
}

export interface SDLCProcessingRun {
  run_id: string;
  task_description: string;
  trigger_source: string | null;
  started_at: string | null;
  elapsed_seconds: number | null;
  completed_agents: string[];
  in_progress_agents: string[];
  total_agents_completed: number;
  agent_details: Array<{
    agent_name: string;
    status: "completed" | "running";
    success: boolean | null;
    quality_score: number | null;
    input_tokens: number | null;
    cost_usd: number;
    started_at: string | null;
    completed_at: string | null;
  }>;
}

export interface SDLCProcessingResponse {
  active_runs: SDLCProcessingRun[];
  count: number;
}

export interface SDLCAgentRunHistoryItem {
  id: number;
  task_run_id: number;
  invocation_number: number;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_usd: number;
  success: boolean;
  quality_score: number | null;
  tools_called: string[];
  error_message: string;
  started_at: string | null;
  completed_at: string | null;
}

// ── SDLC Audit System ────────────────────────────────────────────────────────

export interface AuditFinding {
  id: string;
  category: string;
  severity: string;
  file: string;
  line?: number;
  description: string;
  suggestion: string;
}

export interface AuditReportSummary {
  report_id: string;
  status: string;
  findings_count: number;
  triggered_by?: string;
  started_at: string;
  completed_at?: string;
}

export interface AuditReportFull extends AuditReportSummary {
  findings: AuditFinding[];
  delta_vs_previous?: {
    new: AuditFinding[];
    resolved: AuditFinding[];
    unchanged_count: number;
  };
  previous_report_id?: string;
  fix_task_run_id?: string;
  fix_instructions?: string;
  markdown_report?: string;
  error_message?: string;
}

// ── Robo-Advisor (Phase K.7) ──────────────────────────────────────────

export interface RoboAdvisorRegime {
  regime: string;
  probability: number;
  duration_days: number;
  avg_return: number;
  volatility: number;
  sharpe_ratio: number;
  max_drawdown: number;
  likely_next_regime: string | null;
  transition_probability: number;
  risk_adjustment: number;
}

export interface RoboAdvisorProfile {
  id: number;
  user_id: number;
  risk_scale: number;
  rebalance_frequency: string;
  drift_threshold: number;
  auto_rebalance: boolean;
  asset_constraints: Record<string, { min: number; max: number }> | null;
  excluded_symbols: string[] | null;
  benchmark_symbol: string;
}

export interface RoboAdvisorSnapshot {
  id: number;
  regime: string;
  probability: number;
  risk_adjustment: number;
  avg_return: number;
  volatility: number;
  sharpe_ratio: number;
  max_drawdown: number;
  likely_next_regime: string | null;
  transition_probability: number;
  raw_allocation: Record<string, number> | null;
  adjusted_allocation: Record<string, number> | null;
  benchmark_symbol: string | null;
  detected_at: string | null;
}

export interface RoboAdvisorAnalyseResponse {
  regime: RoboAdvisorRegime;
  allocation: {
    raw: Record<string, number>;
    adjusted: Record<string, number>;
  };
  rebalance_plan: {
    should_rebalance: boolean;
    drift: Record<string, number>;
    actions: Array<{ asset_class: string; direction: string; amount: number }>;
  } | null;
  snapshot_id: number;
  profile: RoboAdvisorProfile;
}

export interface RoboAdvisorStatusResponse {
  profile: RoboAdvisorProfile;
  latest_snapshot: RoboAdvisorSnapshot | null;
}

export interface RoboAdvisorHistoryResponse {
  total: number;
  limit: number;
  offset: number;
  snapshots: RoboAdvisorSnapshot[];
}

export interface RoboAdvisorPreferencesUpdate {
  risk_scale?: number;
  rebalance_frequency?: string;
  drift_threshold?: number;
  auto_rebalance?: boolean;
  asset_constraints?: Record<string, { min: number; max: number }> | null;
  excluded_symbols?: string[] | null;
  benchmark_symbol?: string;
}

// =============================================================================
// AI Company Description
// =============================================================================

export interface CompanyDescriptionResponse {
  ticker: string;
  company_name: string | null;
  description: string | null;
  ai_provider: string | null;
  model_used: string | null;
  generated_at: string | null;
  expires_at: string | null;
  hit_count: number;
  cached: boolean;
  error: string | null;
}

// ── Unified Positions ────────────────────────────────────────────────────────

export interface UnifiedPosition {
  id: number;
  portfolio_id: number;
  ticker: string;
  company_name: string | null;
  quantity: number;
  avg_cost: number;
  current_price: number;
  market_value: number;
  cost_basis: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  realized_pnl: number;
  weight: number;
  target_weight: number | null;
  source: string;
  side: string;
  is_paper: boolean;
  notes: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface UnifiedPositionsResponse {
  positions: UnifiedPosition[];
  count: number;
  total_value: number;
  total_cost_basis: number;
  total_unrealized_pnl: number;
  total_unrealized_pnl_pct: number;
}

export interface BundlePositionsRequest {
  name: string;
  description?: string;
  position_ids: number[];
}

export interface BundlePositionsResponse {
  portfolio_id: number;
  portfolio_name: string;
  positions_moved: number;
  total_value: number;
  message: string;
}

export interface PositionUpdateRequest {
  notes?: string;
  target_weight?: number;
}

export interface PortfolioAnalyticsResponse {
  portfolio_id: string;
  holdings_count: number;
  total_value?: number;
  weights?: Record<string, number>;
  sector_allocation: Record<string, number>;
  concentration: {
    hhi: number;
    hhi_label?: string;
    top_5_pct: number;
  };
  risk_metrics?: Record<string, number>;
}

// ── Guided Portfolio Wizard ───────────────────────────────────────────────

export type InvestmentGoalType =
  | "growth"
  | "income"
  | "preservation"
  | "balanced"
  | "retirement"
  | "education";

export type ExperienceLevel = "beginner" | "intermediate" | "advanced";

/** Payload for POST /api/v1/portfolios/guided */
export interface GuidedPortfolioPayload {
  risk_score: number;
  investment_goal: InvestmentGoalType;
  capital: number;
  time_horizon_years: number;
  preferred_sectors: string[];
  excluded_sectors: string[];
  esg_only: boolean;
  experience_level: ExperienceLevel;
  strategy_id: number;
  portfolio_name: string;
  max_positions: number;
}

/** Response from POST /api/v1/portfolios/guided */
export interface GuidedPortfolioResponse {
  portfolio_id: string;
  portfolio_name: string;
  strategy_id: number;
  strategy_name: string;
  capital: number;
  positions_created: number;
  target_allocation: Record<string, number>;
  message: string;
}

// ── RL Lab (Phase 3) ──────────────────────────────────────────────────────

export interface RLModelMetrics {
  total_return: number;
  annualised_return: number;
  annualised_volatility: number;
  sharpe_ratio: number;
  max_drawdown: number;
  calmar_ratio: number;
}

export interface RLModel {
  id: number;
  name: string;
  description?: string;
  status: string;
  symbols: string[];
  reward_config: Record<string, number>;
  training_params: Record<string, number>;
  train_metrics?: RLModelMetrics;
  val_metrics?: RLModelMetrics;
  test_metrics?: RLModelMetrics;
  model_path?: string;
  deployed_portfolio_id?: number;
  celery_task_id?: string;
  progress_pct: number;
  error_message?: string;
  created_at: string;
  trained_at?: string;
  deployed_at?: string;
}

export interface RLModelCreateRequest {
  name: string;
  symbols: string[];
  reward_config: Record<string, number>;
  training_params: Record<string, number>;
  description?: string;
}

export interface RLModelCreateResponse {
  id: number;
  celery_task_id: string | null;
  status: string;
}

export interface RLModelStatusResponse {
  status: string;
  progress_pct: number;
  error_message?: string;
}

export interface RLPredictResponse {
  weights: Record<string, number>;
  method: string;
}

export interface RLDeployResponse {
  portfolio_id: number;
  portfolio_name: string;
  positions: Array<{ ticker: string; weight: number; quantity: number }>;
}

// ── International Macro (DBnomics) ───────────────────────────────────────────

export interface InternationalIndicator {
  name: string;
  value: number;
  date: string;
  current: number | null;
  prev_month: number | null;
  prev_year: number | null;
  unit: string;
  frequency: string;
  last_date: string;
}

export interface InternationalMacroResponse {
  region: string;
  indicators: Record<string, InternationalIndicator>;
  signals: Array<{ signal: string; level: string; description: string }>;
  last_updated: string;
}

export interface MacroRegimeSignal {
  indicator: string;
  signal: string;
  detail: string;
}

export interface MacroRegimeResponse {
  regime: "bull" | "bear" | "neutral";
  signals: MacroRegimeSignal[];
  snapshot: Record<string, number>;
  last_updated: string;
}

export interface MacroRateCurrentResponse {
  country: string;
  risk_free_rate: number;
  risk_free_rate_pct: number;
  inflation_rate: number;
  inflation_rate_pct: number;
  estimated_growth_rate: number;
  estimated_growth_rate_pct: number;
  last_updated: string;
}
