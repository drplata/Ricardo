# Robo-Advisor Database Data Dictionary

## Overview

This document provides a comprehensive data dictionary for the Multi-Agent AI Robo-Advisor PostgreSQL database. It includes all tables, columns, data types, relationships, transformations, and related variables.

**Database System:** PostgreSQL 16.11 (SQLAlchemy 2.0.46 ORM)
**Last Updated:** February 20, 2026
**Schema Version:** 5.6.0 (Phase 3 + Audit Remediation)
**Total Tables:** 68 (38 populated, 30 user-generated/auto-populating)

---

## Table of Contents

1. [User & Authentication](#user--authentication)
2. [Portfolio Management](#portfolio-management)
3. [Investment Analysis](#investment-analysis)
4. [Strategy System](#strategy-system)
5. [Market Data Cache](#market-data-cache)
6. [Audit & Security](#audit--security)
7. [Broker Integration (Phase 3)](#broker-integration-phase-3)
8. [Advanced Analytics (Phase 3)](#advanced-analytics-phase-3)
9. [News & AI Signals (Phase 3)](#news--ai-signals-phase-3)
10. [Data Relationships Diagram](#data-relationships)
11. [Data Transformations](#data-transformations)
12. [Data Lineage & Provider Mappings](#data-lineage--provider-mappings)
13. [Frontend Data Structures](#frontend-data-structures-nextjs-v50)
14. [Billing & Subscriptions](#billing--subscriptions)
15. [Admin & Platform Config](#admin--platform-config)
16. [AI & LLM Service](#ai--llm-service)
17. [Custom Strategies & KPIs](#custom-strategies--kpis)
18. [Data Providers](#data-providers)
19. [Operations & Monitoring](#operations--monitoring)
20. [Strategy System (Extended)](#strategy-system-extended)
21. [Core Models (Additional)](#core-models-additional)
22. [Fundamental Cache](#fundamental-cache)
23. [Signal Distribution](#signal-distribution)
24. [User Alerts](#user-alerts)
25. [API Cost Tracking](#api-cost-tracking)

---

## User & Authentication

### Table: `users`

**Description:** Core user account model with full authentication support including 2FA, RBAC, and security tracking.

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key | PRIMARY KEY |
| `username` | VARCHAR(50) | NO | - | Unique username | UNIQUE, INDEX |
| `email` | VARCHAR(100) | NO | - | User email address | UNIQUE, INDEX |
| `password_hash` | VARCHAR(255) | NO | - | Argon2id hashed password | - |
| `password_changed_at` | DATETIME | YES | NULL | Last password change timestamp | - |
| `role` | VARCHAR(50) | NO | 'user' | RBAC role | INDEX |
| `is_active` | BOOLEAN | NO | TRUE | Account active status | - |
| `is_verified` | BOOLEAN | NO | FALSE | Account verified status | - |
| `email_verified` | BOOLEAN | YES | FALSE | Email verification status | - |
| `email_verification_token` | VARCHAR(64) | YES | NULL | Token for email verification | - |
| `email_verification_sent_at` | DATETIME | YES | NULL | When verification email was sent | - |
| `totp_enabled` | BOOLEAN | YES | FALSE | 2FA enabled flag | - |
| `totp_secret` | VARCHAR(64) | YES | NULL | TOTP secret (Base32 encoded) | ENCRYPTED |
| `totp_secret_pending` | VARCHAR(64) | YES | NULL | Pending TOTP secret during setup | - |
| `totp_backup_codes` | JSON | YES | NULL | One-time backup codes | ENCRYPTED |
| `totp_enabled_at` | DATETIME | YES | NULL | When 2FA was enabled | - |
| `failed_login_attempts` | INTEGER | YES | 0 | Failed login counter | - |
| `locked_until` | DATETIME | YES | NULL | Account lock expiry | - |
| `last_login` | DATETIME | YES | NULL | Last successful login | - |
| `last_login_ip` | VARCHAR(45) | YES | NULL | Last login IP (IPv6 compatible) | - |
| `password_reset_token` | VARCHAR(64) | YES | NULL | Password reset token | - |
| `password_reset_expires` | DATETIME | YES | NULL | Reset token expiry | - |
| `risk_tolerance` | ENUM | YES | 'MODERATE' | User risk tolerance | RiskTolerance |
| `default_capital` | FLOAT | YES | 10000.0 | Default investment capital | - |
| `first_name` | VARCHAR(50) | YES | NULL | User first name | - |
| `last_name` | VARCHAR(50) | YES | NULL | User last name | - |
| `phone` | VARCHAR(20) | YES | NULL | Phone number | - |
| `timezone` | VARCHAR(50) | YES | 'UTC' | User timezone | - |
| `created_at` | DATETIME | YES | utcnow() | Account creation timestamp | - |
| `updated_at` | DATETIME | YES | utcnow() | Last update timestamp | ON UPDATE |

**Indexes:**
- `ix_user_role` on `role`
- `ix_user_active_verified` on `is_active`, `is_verified`

**Relationships:**
- One-to-Many → `user_portfolios`
- One-to-Many → `watchlists`
- One-to-Many → `analysis_results`
- One-to-Many → `user_sessions`
- One-to-Many → `audit_logs`

**Roles Enum:**
- `guest` - Limited read access
- `user` - Standard user
- `premium_user` - Premium features
- `analyst` - Analysis capabilities
- `admin` - Administrative access
- `super_admin` - Full system access

---

### Table: `user_sessions`

**Description:** Active user session tracking for security and session management.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `session_id` | VARCHAR(64) | NO | - | Unique session identifier |
| `user_id` | INTEGER | NO | - | Foreign key to users |
| `user_agent` | VARCHAR(500) | YES | NULL | Browser/client info |
| `ip_address` | VARCHAR(45) | YES | NULL | Client IP address |
| `device_type` | VARCHAR(50) | YES | NULL | Device type (desktop/mobile/tablet) |
| `browser` | VARCHAR(100) | YES | NULL | Browser name |
| `os` | VARCHAR(100) | YES | NULL | Operating system |
| `is_active` | BOOLEAN | YES | TRUE | Session active status |
| `is_remembered` | BOOLEAN | YES | FALSE | "Remember me" flag |
| `last_activity` | DATETIME | YES | utcnow() | Last activity timestamp |
| `activity_count` | INTEGER | YES | 0 | Activity counter |
| `created_at` | DATETIME | YES | utcnow() | Session creation time |
| `expires_at` | DATETIME | NO | - | Session expiry time |
| `revoked_at` | DATETIME | YES | NULL | Manual revocation time |

---

### Table: `login_attempts`

**Description:** Track login attempts for security monitoring and rate limiting.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `username` | VARCHAR(50) | NO | - | Attempted username |
| `ip_address` | VARCHAR(45) | YES | NULL | Client IP address |
| `user_agent` | VARCHAR(500) | YES | NULL | Client user agent |
| `success` | BOOLEAN | NO | - | Login success flag |
| `failure_reason` | VARCHAR(100) | YES | NULL | Reason for failure |
| `attempted_at` | DATETIME | NO | utcnow() | Attempt timestamp |

---

## Portfolio Management

### Table: `user_portfolios`

**Description:** User investment portfolios with target allocations and settings.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | NO | - | Foreign key to users |
| `portfolio_name` | VARCHAR(100) | NO | - | Portfolio name |
| `description` | TEXT | YES | NULL | Portfolio description |
| `target_allocation` | JSON | YES | NULL | Target allocation map {"AAPL": 0.2} |
| `risk_tolerance` | ENUM | YES | NULL | Portfolio risk level |
| `rebalance_threshold` | FLOAT | YES | 0.05 | Drift threshold (5%) |
| `is_active` | BOOLEAN | YES | TRUE | Portfolio active status |
| `created_at` | DATETIME | YES | utcnow() | Creation timestamp |
| `updated_at` | DATETIME | YES | utcnow() | Last update timestamp |

**Constraints:**
- UNIQUE (`user_id`, `portfolio_name`)

**Computed Properties:**
- `total_value` - Sum of current values from investments
- `total_cost` - Sum of cost basis from investments

---

### Table: `investments`

**Description:** Individual stock holdings within a portfolio.

| Column | Data Type | Nullable | Default | Description | Transformations |
|--------|-----------|----------|---------|-------------|-----------------|
| `id` | INTEGER | NO | autoincrement | Primary key | - |
| `portfolio_id` | INTEGER | NO | - | Foreign key to portfolios | - |
| `ticker` | VARCHAR(10) | NO | - | Stock ticker symbol | UPPERCASE, VALIDATED |
| `company_name` | VARCHAR(200) | YES | NULL | Company name | - |
| `quantity` | FLOAT | NO | - | Number of shares | - |
| `purchase_price` | FLOAT | NO | - | Average purchase price | - |
| `purchase_date` | DATE | NO | - | Purchase date | - |
| `current_price` | FLOAT | YES | NULL | Latest price | UPDATED via market data |
| `current_value` | FLOAT | YES | NULL | quantity × current_price | COMPUTED |
| `last_updated` | DATETIME | YES | NULL | Price update timestamp | - |
| `notes` | TEXT | YES | NULL | Investment notes | - |
| `created_at` | DATETIME | YES | utcnow() | Creation timestamp | - |
| `updated_at` | DATETIME | YES | utcnow() | Update timestamp | - |

**Computed Properties:**
- `gain_loss` = (current_price - purchase_price) × quantity
- `gain_loss_percent` = (current_price - purchase_price) / purchase_price

---

### Table: `watchlists`

**Description:** User watchlists for tracking stocks of interest.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | NO | - | Foreign key to users |
| `name` | VARCHAR(100) | NO | - | Watchlist name |
| `description` | TEXT | YES | NULL | Description |
| `created_at` | DATETIME | YES | utcnow() | Creation timestamp |
| `updated_at` | DATETIME | YES | utcnow() | Update timestamp |

---

### Table: `watchlist_stocks`

**Description:** Stocks in a watchlist with alert settings.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `watchlist_id` | INTEGER | NO | - | Foreign key to watchlists |
| `ticker` | VARCHAR(10) | NO | - | Stock ticker |
| `company_name` | VARCHAR(200) | YES | NULL | Company name |
| `target_price_high` | FLOAT | YES | NULL | Alert if price exceeds |
| `target_price_low` | FLOAT | YES | NULL | Alert if price drops below |
| `notes` | TEXT | YES | NULL | Notes |
| `added_at` | DATETIME | YES | utcnow() | When added |

**Constraints:**
- UNIQUE (`watchlist_id`, `ticker`)

---

## Investment Analysis

### Table: `analysis_results`

**Description:** Stored analysis results from AI agents.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | YES | NULL | Foreign key to users |
| `ticker` | VARCHAR(10) | NO | - | Analyzed stock ticker |
| `analysis_type` | ENUM | NO | - | Type of analysis |
| `result_data` | JSON | NO | - | Full analysis results |
| `verdict` | VARCHAR(20) | YES | NULL | BUY/SELL/HOLD |
| `confidence` | FLOAT | YES | NULL | Confidence score (0-100) |
| `target_price` | FLOAT | YES | NULL | Target price |
| `current_price` | FLOAT | YES | NULL | Price at analysis time |
| `analyzed_at` | DATETIME | YES | utcnow() | Analysis timestamp |

**Analysis Types:**
- `FUNDAMENTAL` - Financial ratio analysis
- `TECHNICAL` - Chart pattern analysis
- `SENTIMENT` - News/social sentiment
- `FULL` - Comprehensive multi-agent analysis

---

### Table: `stock_valuations`

**Description:** Detailed stock valuations from comprehensive analysis.

| Column | Data Type | Nullable | Default | Description | Source |
|--------|-----------|----------|---------|-------------|--------|
| `id` | INTEGER | NO | autoincrement | Primary key | - |
| `ticker` | VARCHAR(10) | NO | - | Stock ticker | User Input |
| `company_name` | VARCHAR(200) | YES | NULL | Company name | yfinance |
| `sector` | VARCHAR(100) | YES | NULL | Market sector | yfinance |
| `industry` | VARCHAR(100) | YES | NULL | Industry | yfinance |

**Fundamental Analysis Fields:**

| Column | Type | Description | Calculation Method |
|--------|------|-------------|-------------------|
| `dcf_value` | FLOAT | DCF intrinsic value | 5-year FCF projection discounted at per-company WACC (CAPM + synthetic debt rating; live Rf from ^TNX) |
| `ddm_value` | FLOAT | Dividend discount value | Gordon Growth Model: D1 / (r - g) |
| `comparable_value` | FLOAT | Peer comparison value | Industry median multiples |
| `residual_income_value` | FLOAT | Residual income value | Book value + PV of excess ROE |
| `intrinsic_value` | FLOAT | Weighted composite value | 35% DCF + 20% DDM + 30% Comps + 15% RI |
| `current_price` | FLOAT | Current market price | Real-time quote |
| `upside_potential` | FLOAT | (intrinsic - current) / current | Computed |
| `pe_ratio` | FLOAT | Price/Earnings | price / EPS |
| `pb_ratio` | FLOAT | Price/Book | price / book_value_per_share |
| `ps_ratio` | FLOAT | Price/Sales | market_cap / revenue |
| `peg_ratio` | FLOAT | PE/Growth | PE / earnings_growth |
| `ev_ebitda` | FLOAT | Enterprise Value / EBITDA | (mkt_cap + debt - cash) / EBITDA |
| `roe` | FLOAT | Return on Equity | net_income / shareholders_equity |
| `roa` | FLOAT | Return on Assets | net_income / total_assets |
| `roic` | FLOAT | Return on Invested Capital | NOPAT / invested_capital |
| `gross_margin` | FLOAT | Gross Margin | (revenue - COGS) / revenue |
| `operating_margin` | FLOAT | Operating Margin | operating_income / revenue |
| `net_margin` | FLOAT | Net Margin | net_income / revenue |
| `revenue_growth` | FLOAT | YoY Revenue Growth | (rev_t - rev_t-1) / rev_t-1 |
| `earnings_growth` | FLOAT | YoY Earnings Growth | (eps_t - eps_t-1) / eps_t-1 |
| `fcf_growth` | FLOAT | FCF Growth | (fcf_t - fcf_t-1) / fcf_t-1 |
| `current_ratio` | FLOAT | Current Ratio | current_assets / current_liabilities |
| `quick_ratio` | FLOAT | Quick Ratio | (CA - inventory) / CL |
| `debt_to_equity` | FLOAT | Debt/Equity | total_debt / shareholders_equity |
| `interest_coverage` | FLOAT | Interest Coverage | EBIT / interest_expense |
| `dividend_yield` | FLOAT | Dividend Yield | annual_dividend / price |
| `payout_ratio` | FLOAT | Dividend Payout | dividends / net_income |
| `dividend_growth_5yr` | FLOAT | 5-year DPS CAGR | Compound annual growth |
| `fundamental_score` | FLOAT | Fundamental Score (0-100) | Weighted ratio scoring |
| `fundamental_verdict` | VARCHAR(20) | BUY/SELL/HOLD | Based on score thresholds |
| `fundamental_confidence` | FLOAT | Analysis confidence | Data completeness measure |

**Technical Analysis Fields:**

| Column | Type | Description | Calculation |
|--------|------|-------------|-------------|
| `sma_20` | FLOAT | 20-day Simple Moving Average | Mean of last 20 closes |
| `sma_50` | FLOAT | 50-day SMA | Mean of last 50 closes |
| `sma_200` | FLOAT | 200-day SMA | Mean of last 200 closes |
| `ema_12` | FLOAT | 12-day Exponential MA | EMA with span=12 |
| `ema_26` | FLOAT | 26-day EMA | EMA with span=26 |
| `rsi_14` | FLOAT | 14-day RSI | 100 - (100 / (1 + RS)) |
| `macd` | FLOAT | MACD Line | EMA_12 - EMA_26 |
| `macd_signal` | FLOAT | MACD Signal | 9-day EMA of MACD |
| `macd_histogram` | FLOAT | MACD Histogram | MACD - Signal |
| `stochastic_k` | FLOAT | Stochastic %K | (C - L14) / (H14 - L14) × 100 |
| `stochastic_d` | FLOAT | Stochastic %D | 3-day SMA of %K |
| `bollinger_upper` | FLOAT | Upper Bollinger Band | SMA_20 + 2 × σ |
| `bollinger_lower` | FLOAT | Lower Bollinger Band | SMA_20 - 2 × σ |
| `atr_14` | FLOAT | 14-day ATR | Average True Range |
| `volume_sma_20` | FLOAT | 20-day Volume SMA | Mean volume |
| `obv` | FLOAT | On-Balance Volume | Cumulative volume flow |
| `support_level` | FLOAT | Support Price | Recent low pivot |
| `resistance_level` | FLOAT | Resistance Price | Recent high pivot |
| `technical_signal` | VARCHAR(20) | BUY/SELL/HOLD | Based on indicators |
| `technical_score` | FLOAT | Technical Score (0-100) | Indicator consensus |
| `technical_confidence` | FLOAT | Analysis confidence | Signal agreement |

**Sentiment Analysis Fields:**

| Column | Type | Description | Source |
|--------|------|-------------|--------|
| `news_sentiment` | FLOAT | News sentiment (-1 to 1) | TextBlob/VADER |
| `social_sentiment` | FLOAT | Social media sentiment | Reddit/Twitter API |
| `analyst_sentiment` | FLOAT | Analyst consensus | yfinance recommendations |
| `positive_mentions` | INTEGER | Positive mention count | News analysis |
| `negative_mentions` | INTEGER | Negative mention count | News analysis |
| `neutral_mentions` | INTEGER | Neutral mention count | News analysis |
| `recent_headlines` | JSON | Recent news headlines | DuckDuckGo news |
| `news_volume` | INTEGER | News article count | - |
| `analyst_buy` | INTEGER | Buy ratings count | yfinance |
| `analyst_hold` | INTEGER | Hold ratings count | yfinance |
| `analyst_sell` | INTEGER | Sell ratings count | yfinance |
| `price_target_mean` | FLOAT | Mean analyst target | yfinance |
| `price_target_high` | FLOAT | Highest target | yfinance |
| `price_target_low` | FLOAT | Lowest target | yfinance |
| `sentiment_score` | FLOAT | Overall sentiment (0-100) | Weighted composite |
| `sentiment_verdict` | VARCHAR(20) | POSITIVE/NEGATIVE/NEUTRAL | - |
| `panic_detected` | BOOLEAN | Panic keywords found | Keyword matching |
| `fear_greed_index` | FLOAT | Market fear/greed (0-100) | Multiple indicators |

**Composite Analysis Fields:**

| Column | Type | Description |
|--------|------|-------------|
| `overall_score` | FLOAT | Combined score (0-100) |
| `overall_verdict` | VARCHAR(20) | BUY/SELL/HOLD |
| `overall_confidence` | FLOAT | Analysis confidence |
| `action` | VARCHAR(20) | Recommended action |
| `target_price` | FLOAT | Suggested target |
| `stop_loss_price` | FLOAT | Suggested stop loss |
| `volatility` | FLOAT | Historical volatility |
| `beta` | FLOAT | Market beta |
| `var_95` | FLOAT | 95% Value at Risk |
| `max_drawdown` | FLOAT | Maximum drawdown |
| `analyzed_at` | DATETIME | Analysis timestamp |
| `analyzed_by_user_id` | INTEGER | User who ran analysis |
| `analysis_duration_ms` | INTEGER | Processing time |
| `data_freshness` | VARCHAR(20) | Data age indicator |
| `expires_at` | DATETIME | When analysis becomes stale |
| `is_stale` | BOOLEAN | Staleness flag |

---

## Strategy System

### Table: `investment_strategies`

**Description:** Investment strategy definitions with rules and parameters.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `name` | VARCHAR(200) | NO | - | Strategy name |
| `slug` | VARCHAR(200) | NO | - | URL-friendly name |
| `description` | TEXT | YES | NULL | Short description |
| `detailed_description` | TEXT | YES | NULL | Full description |
| `category` | ENUM | NO | - | Strategy category |
| `sub_category` | VARCHAR(100) | YES | NULL | Sub-category |
| `risk_level` | ENUM | NO | - | Risk level |
| `time_horizon` | ENUM | NO | - | Investment horizon |
| `best_market_condition` | ENUM | YES | ALL_CONDITIONS | Optimal conditions |
| `worst_market_condition` | ENUM | YES | NULL | Worst conditions |
| `entry_rules` | JSON | YES | NULL | Entry conditions |
| `exit_rules` | JSON | YES | NULL | Exit conditions |
| `position_sizing_rules` | JSON | YES | NULL | Position sizing logic |
| `rebalancing_rules` | JSON | YES | NULL | Rebalancing logic |
| `screening_criteria` | JSON | YES | NULL | Stock selection criteria |
| `universe` | VARCHAR(50) | YES | 'sp500' | Stock universe |
| `sector_focus` | JSON | YES | NULL | Focused sectors |
| `sector_exclusions` | JSON | YES | NULL | Excluded sectors |
| `expected_annual_return` | FLOAT | YES | NULL | Expected return |
| `expected_volatility` | FLOAT | YES | NULL | Expected volatility |
| `expected_sharpe_ratio` | FLOAT | YES | NULL | Expected Sharpe |
| `expected_sortino_ratio` | FLOAT | YES | NULL | Expected Sortino |
| `expected_max_drawdown` | FLOAT | YES | NULL | Expected max DD |
| `win_rate` | FLOAT | YES | NULL | Historical win rate |
| `profit_factor` | FLOAT | YES | NULL | Profit factor |
| `backtest_start_date` | DATETIME | YES | NULL | Backtest start |
| `backtest_end_date` | DATETIME | YES | NULL | Backtest end |
| `backtest_cagr` | FLOAT | YES | NULL | Backtest CAGR |
| `backtest_sharpe` | FLOAT | YES | NULL | Backtest Sharpe |
| `backtest_max_drawdown` | FLOAT | YES | NULL | Backtest max DD |
| `backtest_total_trades` | INTEGER | YES | NULL | Total trades |
| `typical_turnover` | FLOAT | YES | NULL | Annual turnover |
| `estimated_transaction_costs` | FLOAT | YES | NULL | Est. costs % |
| `minimum_capital` | FLOAT | YES | 10000 | Min capital required |
| `maximum_positions` | INTEGER | YES | 20 | Max positions |
| `minimum_positions` | INTEGER | YES | 5 | Min positions |
| `data_requirements` | JSON | YES | NULL | Required data feeds |
| `computation_complexity` | VARCHAR(20) | YES | NULL | Complexity level |
| `rebalancing_frequency` | VARCHAR(50) | YES | NULL | Rebalance timing |
| `suitable_for_beginners` | BOOLEAN | YES | FALSE | Beginner suitable |
| `requires_active_management` | BOOLEAN | YES | FALSE | Active management |
| `tax_efficient` | BOOLEAN | YES | TRUE | Tax efficient |
| `author` | VARCHAR(100) | YES | NULL | Strategy author |
| `source` | VARCHAR(200) | YES | NULL | Academic/practitioner |
| `version` | VARCHAR(20) | YES | '1.0' | Strategy version |
| `is_active` | BOOLEAN | YES | TRUE | Active status |
| `is_verified` | BOOLEAN | YES | FALSE | Verified status |
| `dynamic_expected_return` | FLOAT | YES | NULL | Calculated from aligned stocks' 3Y returns (weekly refresh) |
| `last_return_calculated_at` | DATETIME | YES | NULL | When dynamic return was last calculated |
| `created_at` | DATETIME | YES | utcnow() | Creation time |
| `updated_at` | DATETIME | YES | utcnow() | Update time |

**Strategy Categories:**
- `VALUE` - Value investing
- `GROWTH` - Growth investing
- `MOMENTUM` - Momentum strategies
- `INCOME` - Dividend/income focus
- `QUALITY` - Quality factor
- `VOLATILITY` - Low volatility
- `ARBITRAGE` - Arbitrage strategies
- `MACRO` - Macro economic
- `QUANTITATIVE` - Quant strategies
- `EVENT_DRIVEN` - Event driven
- `ALTERNATIVE` - Alternative investments
- `MULTI_FACTOR` - Multi-factor
- `SECTOR` - Sector rotation
- `THEMATIC` - Thematic investing
- `ESG` - ESG focused

---

### Table: `stock_strategy_alignments`

**Description:** Maps stocks to strategies with alignment scores.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `ticker` | VARCHAR(10) | NO | - | Stock ticker |
| `company_name` | VARCHAR(200) | YES | NULL | Company name |
| `sector` | VARCHAR(100) | YES | NULL | Sector |
| `industry` | VARCHAR(100) | YES | NULL | Industry |
| `strategy_id` | INTEGER | NO | - | FK to strategies |
| `alignment_score` | FLOAT | YES | NULL | Alignment score (0-100) |
| `alignment_strength` | ENUM | YES | NULL | STRONG/MODERATE/LOOSE/WEAK |
| `criteria_matches` | JSON | YES | NULL | Which criteria matched |
| `criteria_values` | JSON | YES | NULL | Actual values |
| `criteria_met_count` | INTEGER | YES | NULL | Criteria met count |
| `criteria_total_count` | INTEGER | YES | NULL | Total criteria |
| `current_price` | FLOAT | YES | NULL | Current price |
| `pe_ratio` | FLOAT | YES | NULL | P/E ratio |
| `pb_ratio` | FLOAT | YES | NULL | P/B ratio |
| `dividend_yield` | FLOAT | YES | NULL | Dividend yield |
| `market_cap` | FLOAT | YES | NULL | Market cap |
| `last_screened_at` | DATETIME | YES | NULL | Last screening time |
| `last_detailed_at` | DATETIME | YES | NULL | Last detailed analysis |
| `screening_source` | VARCHAR(20) | YES | NULL | Screening source |
| `latest_valuation_id` | INTEGER | YES | NULL | FK to valuations |
| `is_active` | BOOLEAN | YES | TRUE | Active status |
| `created_at` | DATETIME | YES | utcnow() | Creation time |
| `updated_at` | DATETIME | YES | utcnow() | Update time |

**Alignment Strength Enum:**
- `STRONG` - 80-100% match
- `MODERATE` - 60-79% match
- `LOOSE` - 40-59% match
- `WEAK` - Below 40%

---

### Table: `factors`

**Description:** Investment factor definitions (Fama-French, momentum, etc.)

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `name` | VARCHAR(100) | NO | - | Factor name |
| `code` | VARCHAR(20) | NO | - | Factor code (MKT, SMB, HML) |
| `description` | TEXT | YES | NULL | Description |
| `category` | VARCHAR(50) | YES | NULL | Factor category |
| `long_description` | TEXT | YES | NULL | Detailed description |
| `academic_source` | VARCHAR(200) | YES | NULL | Academic paper source |
| `typical_premium` | FLOAT | YES | NULL | Historical premium |
| `typical_volatility` | FLOAT | YES | NULL | Typical volatility |
| `calculation_method` | TEXT | YES | NULL | How to calculate |
| `data_requirements` | JSON | YES | NULL | Required data |
| `is_active` | BOOLEAN | YES | TRUE | Active status |
| `created_at` | DATETIME | YES | utcnow() | Creation time |

---

### Table: `strategy_factors`

**Description:** Junction table linking investment strategies to factors with weights and directions.
**Source Model:** `src/database/strategy_models.py`
**Seeded by:** `scripts/seed_strategies.py` → `seed_strategy_relationships()` (220 rows)

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `strategy_id` | INTEGER | NO | — | FK → investment_strategies.id (CASCADE delete) |
| `factor_id` | INTEGER | NO | — | FK → factors.id (CASCADE delete) |
| `weight` | FLOAT | YES | NULL | Factor weight in strategy (0.0–1.0) |
| `direction` | VARCHAR(10) | YES | NULL | Factor direction: long, short, neutral |
| `created_at` | DATETIME | YES | utcnow() | Creation time |

**Unique Constraint:** (`strategy_id`, `factor_id`)

---

### Table: `strategy_asset_classes`

**Description:** Junction table linking investment strategies to asset classes with allocation weights.
**Source Model:** `src/database/strategy_models.py`
**Seeded by:** `scripts/seed_strategies.py` → `seed_strategy_relationships()` (312 rows)

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `strategy_id` | INTEGER | NO | — | FK → investment_strategies.id (CASCADE delete) |
| `asset_class_id` | INTEGER | NO | — | FK → asset_classes.id (CASCADE delete) |
| `allocation_weight` | FLOAT | YES | NULL | Target allocation weight (0.0–1.0) |
| `created_at` | DATETIME | YES | utcnow() | Creation time |

**Unique Constraint:** (`strategy_id`, `asset_class_id`)

---

### Table: `strategy_backtests`

**Description:** Backtest results for strategies.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `strategy_id` | INTEGER | NO | - | FK to strategies |
| `start_date` | DATETIME | NO | - | Backtest start |
| `end_date` | DATETIME | NO | - | Backtest end |
| `initial_capital` | FLOAT | YES | 100000 | Starting capital |
| `benchmark` | VARCHAR(20) | YES | 'SPY' | Benchmark ticker |
| `final_value` | FLOAT | YES | NULL | Ending value |
| `total_return` | FLOAT | YES | NULL | Total return % |
| `cagr` | FLOAT | YES | NULL | CAGR % |
| `sharpe_ratio` | FLOAT | YES | NULL | Sharpe ratio |
| `sortino_ratio` | FLOAT | YES | NULL | Sortino ratio |
| `calmar_ratio` | FLOAT | YES | NULL | Calmar ratio |
| `max_drawdown` | FLOAT | YES | NULL | Max drawdown % |
| `max_drawdown_duration` | INTEGER | YES | NULL | Max DD days |
| `total_trades` | INTEGER | YES | NULL | Total trades |
| `winning_trades` | INTEGER | YES | NULL | Winning trades |
| `losing_trades` | INTEGER | YES | NULL | Losing trades |
| `win_rate` | FLOAT | YES | NULL | Win rate % |
| `profit_factor` | FLOAT | YES | NULL | Profit factor |
| `avg_trade_return` | FLOAT | YES | NULL | Avg trade return |
| `avg_win` | FLOAT | YES | NULL | Avg winning trade |
| `avg_loss` | FLOAT | YES | NULL | Avg losing trade |
| `var_95` | FLOAT | YES | NULL | 95% VaR |
| `cvar_95` | FLOAT | YES | NULL | 95% CVaR |
| `beta` | FLOAT | YES | NULL | Beta to benchmark |
| `alpha` | FLOAT | YES | NULL | Alpha |
| `equity_curve` | JSON | YES | NULL | Equity curve data |
| `monthly_returns` | JSON | YES | NULL | Monthly returns |
| `drawdown_series` | JSON | YES | NULL | Drawdown over time |
| `trade_log` | JSON | YES | NULL | Trade records |
| `created_at` | DATETIME | YES | utcnow() | Creation time |

---

## Market Data Cache

### Table: `stock_data`

**Description:** Cached stock data for quick access.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `ticker` | VARCHAR(10) | NO | - | Stock ticker |
| `company_name` | VARCHAR(200) | YES | NULL | Company name |
| `sector` | VARCHAR(100) | YES | NULL | Sector |
| `industry` | VARCHAR(100) | YES | NULL | Industry |
| `current_price` | FLOAT | YES | NULL | Current price |
| `market_cap` | FLOAT | YES | NULL | Market cap |
| `pe_ratio` | FLOAT | YES | NULL | P/E ratio |
| `dividend_yield` | FLOAT | YES | NULL | Dividend yield |
| `fundamentals` | JSON | YES | NULL | Full fundamentals JSON |
| `last_updated` | DATETIME | YES | utcnow() | Last update time |

---

## Audit & Security

### Table: `audit_logs`

**Description:** Security audit trail for compliance and monitoring.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `event_type` | VARCHAR(50) | NO | - | Event type |
| `event_category` | VARCHAR(30) | YES | 'security' | Category |
| `user_id` | INTEGER | YES | NULL | Actor user ID |
| `username` | VARCHAR(50) | YES | NULL | Actor username |
| `target_user_id` | INTEGER | YES | NULL | Target user ID |
| `target_username` | VARCHAR(50) | YES | NULL | Target username |
| `ip_address` | VARCHAR(45) | YES | NULL | Client IP |
| `user_agent` | VARCHAR(500) | YES | NULL | User agent |
| `request_id` | VARCHAR(36) | YES | NULL | Request correlation ID |
| `success` | BOOLEAN | YES | TRUE | Success flag |
| `error_message` | VARCHAR(500) | YES | NULL | Error message |
| `details` | JSON | YES | NULL | Additional details |
| `resource_type` | VARCHAR(50) | YES | NULL | Resource type |
| `resource_id` | VARCHAR(50) | YES | NULL | Resource ID |
| `timestamp` | DATETIME | NO | utcnow() | Event timestamp |

**Event Types:**
- `LOGIN_SUCCESS`, `LOGIN_FAILED`, `LOGOUT`
- `REGISTRATION`, `PASSWORD_CHANGE`, `PASSWORD_RESET_*`
- `TOTP_ENABLED`, `TOTP_DISABLED`, `TOTP_VERIFIED`, `TOTP_FAILED`
- `ACCOUNT_LOCKED`, `ACCOUNT_UNLOCKED`, `ACCOUNT_DISABLED`, `ACCOUNT_ENABLED`
- `ROLE_CHANGED`, `EMAIL_VERIFIED`, `PROFILE_UPDATED`
- `PORTFOLIO_CREATED`, `PORTFOLIO_DELETED`, `TRADE_EXECUTED`
- `SETTINGS_CHANGED`, `SUPER_ADMIN_CREATED`
- `API_KEY_CREATED`, `API_KEY_REVOKED`
- `SESSION_EXPIRED`, `SESSION_REVOKED`

---

### Table: `system_settings`

**Description:** Runtime system configuration storage.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `key` | VARCHAR(100) | NO | - | Setting key |
| `category` | VARCHAR(50) | YES | 'general' | Category |
| `value` | TEXT | YES | NULL | Setting value |
| `value_type` | VARCHAR(20) | YES | 'string' | Value type |
| `description` | VARCHAR(500) | YES | NULL | Description |
| `is_sensitive` | BOOLEAN | YES | FALSE | Hide from logs |
| `is_editable` | BOOLEAN | YES | TRUE | UI editable |
| `last_modified_by` | INTEGER | YES | NULL | Who modified |
| `created_at` | DATETIME | YES | utcnow() | Creation time |
| `updated_at` | DATETIME | YES | utcnow() | Update time |

---

## Broker Integration (Phase 3)

### Table: `broker_connections`

**Description:** Connections to external brokerages (SnapTrade) and paper trading.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | NO | - | FK → users (CASCADE) |
| `provider` | ENUM(BrokerProvider) | NO | - | snaptrade / paper |
| `provider_user_id` | VARCHAR(255) | YES | NULL | SnapTrade userId |
| `provider_user_secret` | TEXT | YES | NULL | SnapTrade userSecret (encrypted) |
| `brokerage_name` | VARCHAR(100) | YES | NULL | e.g. "Fidelity", "Interactive Brokers" |
| `account_id` | VARCHAR(255) | YES | NULL | External account ID |
| `is_active` | BOOLEAN | NO | TRUE | Connection active status |
| `is_primary` | BOOLEAN | NO | FALSE | Primary connection flag |
| `connection_status` | ENUM(ConnectionStatus) | NO | pending | connected/disconnected/error/pending |
| `last_sync_at` | DATETIME | YES | NULL | Last data sync timestamp |
| `error_message` | TEXT | YES | NULL | Last error message |
| `created_at` | DATETIME | NO | utcnow() | Creation timestamp |
| `updated_at` | DATETIME | NO | utcnow() | Last update timestamp |

**Indexes:**
- `ix_broker_conn_user_provider` on (`user_id`, `provider`)

**Enums:**
- `BrokerProvider`: snaptrade, paper
- `ConnectionStatus`: connected, disconnected, error, pending

---

### Table: `paper_trading_accounts`

**Description:** Virtual paper trading accounts with simulated balances.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | NO | - | FK → users (CASCADE), UNIQUE |
| `balance` | NUMERIC(14,2) | NO | 100000.00 | Current cash balance |
| `initial_balance` | NUMERIC(14,2) | NO | 100000.00 | Starting balance |
| `currency` | VARCHAR(10) | NO | USD | Account currency |
| `created_at` | DATETIME | NO | utcnow() | Creation timestamp |
| `updated_at` | DATETIME | NO | utcnow() | Last update timestamp |

**Constraints:**
- UNIQUE on `user_id` (one account per user)
- CHECK `balance >= 0`

**Relationships:**
- One-to-Many → `paper_trading_positions`
- One-to-Many → `paper_trading_orders`

---

### Table: `paper_trading_positions`

**Description:** Current open positions in paper trading accounts.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `account_id` | INTEGER | NO | - | FK → paper_trading_accounts (CASCADE) |
| `ticker` | VARCHAR(20) | NO | - | Stock ticker symbol |
| `shares` | NUMERIC(14,6) | NO | 0 | Number of shares held |
| `avg_cost` | NUMERIC(14,4) | NO | 0 | Average cost per share |
| `opened_at` | DATETIME | NO | utcnow() | Position open timestamp |
| `updated_at` | DATETIME | NO | utcnow() | Last update timestamp |

**Constraints:**
- UNIQUE on (`account_id`, `ticker`)
- CHECK `shares >= 0`

---

### Table: `paper_trading_orders`

**Description:** Order history for paper trading.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `account_id` | INTEGER | NO | - | FK → paper_trading_accounts (CASCADE) |
| `ticker` | VARCHAR(20) | NO | - | Stock ticker symbol |
| `side` | ENUM(PaperOrderSide) | NO | - | buy / sell |
| `order_type` | ENUM(PaperOrderType) | NO | - | market / limit |
| `quantity` | NUMERIC(14,6) | NO | - | Order quantity |
| `limit_price` | NUMERIC(14,4) | YES | NULL | Limit price (if limit order) |
| `filled_price` | NUMERIC(14,4) | YES | NULL | Actual fill price |
| `status` | ENUM(PaperOrderStatus) | NO | pending | pending/filled/cancelled/rejected |
| `submitted_at` | DATETIME | NO | utcnow() | Order submission time |
| `filled_at` | DATETIME | YES | NULL | Order fill time |

**Constraints:**
- CHECK `quantity > 0`

**Indexes:**
- `ix_paper_order_account_status` on (`account_id`, `status`)

**Enums:**
- `PaperOrderSide`: buy, sell
- `PaperOrderType`: market, limit
- `PaperOrderStatus`: pending, filled, cancelled, rejected

---

## Advanced Analytics (Phase 3)

### Table: `chart_states`

**Description:** Saved chart configurations per user per ticker (indicators, drawings, layout).

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | NO | - | FK → users (CASCADE) |
| `ticker` | VARCHAR(20) | NO | - | Stock ticker |
| `timeframe` | VARCHAR(10) | NO | 1D | Chart timeframe (1D, 1W, 1M) |
| `chart_type` | VARCHAR(20) | NO | candlestick | candlestick/ohlc/line/area |
| `indicators` | JSON | YES | NULL | [{name, params, visible}] |
| `drawings` | JSON | YES | NULL | [{type, points, style}] |
| `layout` | VARCHAR(20) | YES | single | single / 2x1 / 2x2 |
| `created_at` | DATETIME | NO | utcnow() | Creation timestamp |
| `updated_at` | DATETIME | NO | utcnow() | Last update timestamp |

**Indexes:**
- UNIQUE on (`user_id`, `ticker`)

---

### Table: `support_resistance_cache`

**Description:** Cached support/resistance level computations.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `ticker` | VARCHAR(20) | NO | - | Stock ticker |
| `period` | VARCHAR(10) | NO | - | 1M, 3M, 6M, 1Y, 2Y |
| `method` | VARCHAR(30) | NO | - | pivot_cluster / volume_profile / fractal |
| `resistance_levels` | JSON | YES | NULL | [{price, strength}] |
| `support_levels` | JSON | YES | NULL | [{price, strength}] |
| `current_position` | VARCHAR(30) | YES | NULL | near_support/near_resistance/mid_range |
| `computed_at` | DATETIME | NO | utcnow() | Computation timestamp |
| `expires_at` | DATETIME | NO | - | Cache expiry |

**Indexes:**
- `ix_sr_cache_ticker_period_method` on (`ticker`, `period`, `method`)

---

## News & AI Signals (Phase 3)

### Table: `news_signal_cache`

**Description:** AI-generated trading signals derived from news analysis.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `ticker` | VARCHAR(20) | NO | - | Stock ticker |
| `signal` | VARCHAR(20) | NO | - | strong_buy/buy/hold/sell/strong_sell |
| `confidence` | FLOAT | NO | 0.0 | Signal confidence (0-1) |
| `reasoning` | TEXT | YES | NULL | AI reasoning text |
| `key_factors` | JSON | YES | NULL | [{factor, impact, emoji}] |
| `article_count` | INTEGER | NO | 0 | Number of articles analyzed |
| `sentiment_comparison` | JSON | YES | NULL | {news_signal, sentiment_score, aligned, divergence_details} |
| `created_at` | DATETIME | NO | utcnow() | Signal generation time |
| `expires_at` | DATETIME | NO | - | Signal expiry |

**Indexes:**
- `ix_news_signal_ticker_created` on (`ticker`, `created_at`)

---

### Table: `news_alerts`

**Description:** User subscriptions for news signal alerts on specific tickers.

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key |
| `user_id` | INTEGER | NO | - | FK → users (CASCADE) |
| `ticker` | VARCHAR(20) | NO | - | Stock ticker |
| `alert_type` | VARCHAR(30) | NO | strong_signal | strong_signal/divergence/any_signal |
| `is_active` | BOOLEAN | NO | TRUE | Alert active status |
| `last_triggered_at` | DATETIME | YES | NULL | Last alert trigger time |
| `created_at` | DATETIME | NO | utcnow() | Alert creation time |

**Indexes:**
- `ix_news_alert_user_ticker` on (`user_id`, `ticker`)

---

## Data Relationships

```
                                    ┌──────────────────┐
                                    │      users       │
                                    └────────┬─────────┘
                                             │
      ┌──────────┬──────────┬────────────────┼────────────────┬──────────┬──────────┐
      │          │          │                │                │          │          │
      ▼          ▼          ▼                ▼                ▼          ▼          ▼
┌──────────┐┌──────────┐┌──────────┐  ┌──────────┐  ┌──────────┐┌──────────┐┌──────────┐
│portfolios││watchlists││analysis  │  │ sessions │  │audit_logs││broker_   ││chart_    │
│          ││          ││_results  │  │          │  │          ││connectns ││states    │
└────┬─────┘└────┬─────┘└──────────┘  └──────────┘  └──────────┘└──────────┘└──────────┘
     │           │                                                    │
     ▼           ▼                                                    │
┌──────────┐┌──────────┐                                              │
│investments││watchlist │                                              ▼
│          ││_stocks   │                                        ┌──────────┐
└──────────┘└──────────┘                                        │paper_    │
                                                                │trading_  │
                                    ┌──────────────────┐        │accounts  │
                                    │investment_strategies│      └────┬─────┘
                                    └────────┬─────────┘              │
                                             │                  ┌─────┴─────┐
      ┌──────────┬───────────────┬───────────┤                  │           │
      │          │               │           │                  ▼           ▼
      ▼          ▼               ▼           ▼           ┌──────────┐┌──────────┐
┌──────────┐┌──────────┐  ┌──────────┐┌──────────┐      │paper_    ││paper_    │
│alignment ││strategy  │  │strategy  ││strategy  │      │positions ││orders    │
│_stocks   ││_perf     │  │_backtests││_signals  │      └──────────┘└──────────┘
└────┬─────┘└──────────┘  └──────────┘└──────────┘
     │                                                  ┌──────────┐┌──────────┐
     ▼                                                  │news_     ││news_     │
┌──────────┐                                            │signal_   ││alerts    │
│stock_    │                                            │cache     ││(→users)  │
│valuations│                                            └──────────┘└──────────┘
└──────────┘
                                                        ┌──────────┐
                                                        │support_  │
                                                        │resistance│
                                                        │_cache    │
                                                        └──────────┘
```

---

## Data Transformations

### Ticker Validation
```python
# All tickers are:
# 1. Converted to uppercase
# 2. Stripped of whitespace
# 3. Validated against regex: ^[A-Z]{1,5}$
# 4. Checked against universe lists (SP500, NASDAQ100, etc.)
```

### Price Calculations
```python
# Current Value = quantity × current_price
# Gain/Loss = (current_price - purchase_price) × quantity
# Gain/Loss % = (current_price - purchase_price) / purchase_price × 100
# Portfolio Total = SUM(current_value for all investments)
```

### Risk Metrics
```python
# Sharpe Ratio = (mean_return - risk_free_rate) / std_dev
# Sortino Ratio = (mean_return - risk_free_rate) / downside_std
# VaR 95% = percentile(returns, 5)
# CVaR 95% = mean(returns where returns <= VaR)
# Max Drawdown = max((peak - trough) / peak)
```

### Sentiment Scoring
```python
# TextBlob polarity: -1.0 to 1.0
# Normalized to 0-100 scale: (polarity + 1) × 50
# Panic keyword detection adds negative weight
# Confidence based on article count and sentiment agreement
```

### Strategy Alignment
```python
# Score = (criteria_met / total_criteria) × 100
# Strength categories:
#   STRONG: score >= 80
#   MODERATE: 60 <= score < 80
#   LOOSE: 40 <= score < 60
#   WEAK: score < 40
```

---

## Data Lineage & Provider Mappings

### External Data Provider → Database Table Mappings

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                         DATA LINEAGE: SOURCE → STORAGE → UI                         │
├─────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                     │
│  FMP API ─────────────┬──→ stock_valuations.dcf_value, current_price                │
│  (300 req/min)        ├──→ fundamental_analysis_cache.fmp_dcf_value, fmp_rating      │
│                       ├──→ stock_strategy_alignments.current_price, pe_ratio          │
│                       ├──→ support_resistance_cache (via analytics_service)           │
│                       └──→ news_signal_cache (via news articles for heuristic)        │
│                                                                                     │
│  yfinance (fallback)──┬──→ stock_valuations (when FMP fails)                         │
│                       └──→ fundamental_analysis_cache (fallback path)                 │
│                                                                                     │
│  Claude API ──────────┬──→ ai_explanations (AI Professor cache)                      │
│  (primary LLM)        ├──→ analysis_results.result_data (AI Committee debate)         │
│                       └──→ news_signal_cache.reasoning (AI signal generation)         │
│                                                                                     │
│  Grok API ────────────┬──→ ai_explanations (fallback for AI Professor)               │
│  (fallback LLM)       └──→ news_signal_cache.reasoning (fallback)                    │
│                                                                                     │
│  SnapTrade API ───────┬──→ broker_connections.provider_user_id/secret                 │
│                       └──→ External: brokerage accounts, positions, orders            │
│                                                                                     │
│  Polygon API ─────────┬──→ stock_valuations (ticker overview, market cap)              │
│  (secondary data)     └──→ fundamental_analysis_cache (company info)                  │
│                                                                                     │
│  Tiingo API ──────────┬──→ stock_valuations (EOD prices, fundamentals)                │
│  (tertiary data)      └──→ fundamental_analysis_cache (P/E, P/B, PEG)                │
│                                                                                     │
│  DuckDuckGo ──────────┬──→ stock_valuations.recent_headlines (sentiment)              │
│                       └──→ news_signal_cache.article_count, key_factors               │
│                                                                                     │
│  Stripe API ──────────┬──→ subscription_tiers, user_subscriptions                     │
│                       └──→ credit_transactions, invoices                              │
│                                                                                     │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### API Route → Database Model Mappings

| API Route Module | Primary DB Models | Operations |
|------------------|-------------------|------------|
| `auth.py` | User, UserSession, LoginAttempt, AuditLog | CRUD, auth tokens |
| `analysis.py` | StockValuation, AnalysisResult, AIExplanation | Deep analysis, committee, explain |
| `analytics_advanced.py` | ChartState, SupportResistanceCache | OHLCV fetch, indicators, S/R, chart state |
| `broker.py` | BrokerConnection, PaperTradingAccount/Position/Order | Connect, trade, positions |
| `news.py` | NewsSignalCache, NewsAlert | Signal gen, compare, alerts CRUD |
| `market.py` | StockData | Quotes, overview, historical, sector |
| `portfolios.py` | UserPortfolio, Investment | CRUD, positions, analysis |
| `strategies.py` | InvestmentStrategy, StockStrategyAlignment | Recommend, aligned stocks |
| `custom_strategies.py` | CustomStrategy, KPI | User strategy CRUD, KPI tracking |
| `trading.py` | (SnapTrade / Paper) | Orders, account, positions |
| `billing.py` | SubscriptionTier, UserSubscription, CreditTransaction | Subscribe, credits, invoices |
| `admin.py` | User, SystemSetting, FeatureFlag, AuditLog | User mgmt, system config |
| `options.py` | (computed, no DB) | Black-Scholes pricing, strategies |
| `crypto.py` | (external APIs) | Crypto quotes, top assets |
| `tax.py` | UserPortfolio, Investment | Tax-loss harvesting analysis |
| `reports.py` | AnalysisResult, UserPortfolio | PDF/Excel/CSV/JSON export |
| `compliance.py` | User, AuditLog | Compliance checks, audit |
| `webhooks.py` | UserSubscription, CreditTransaction | Stripe webhook processing |

### Frontend Page → API Client → Backend Route Data Flow

```
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐    ┌──────────────┐
│  Frontend Page    │───→│  API Client      │───→│  Backend Route   │───→│  DB Model    │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤    ├──────────────┤
│ /dashboard        │    │ marketApi         │    │ market.py         │    │ StockData    │
│ /analysis         │    │ analysisApi       │    │ analysis.py       │    │ StockVal.    │
│ /strategies       │    │ strategyApi       │    │ strategies.py     │    │ InvStrategy  │
│ /strategy-explorer│    │ strategyApi       │    │ strategies.py     │    │ Alignments   │
│ /portfolios       │    │ portfolioApi      │    │ portfolios.py     │    │ UserPortf.   │
│ /watchlist        │    │ watchlistApi      │    │ notifications.py  │    │ Watchlist    │
│ /trading          │    │ tradingApi        │    │ trading.py        │    │ (SnapTrade)  │
│ /billing          │    │ billingApi        │    │ billing.py        │    │ Subscription │
│ /settings         │    │ authApi           │    │ auth.py           │    │ User         │
│ /admin            │    │ adminApi          │    │ admin.py          │    │ SystemSett.  │
│ /broker           │    │ brokerApi         │    │ broker.py         │    │ BrokerConn.  │
│ /analytics/adv.   │    │ analyticsApi      │    │ analytics_adv.py  │    │ ChartState   │
│ /news             │    │ newsSignalApi     │    │ news.py           │    │ NewsSignal   │
│ /options          │    │ optionsApi        │    │ options.py        │    │ (computed)   │
│ /crypto           │    │ cryptoApi         │    │ crypto.py         │    │ (external)   │
│ /tax              │    │ taxApi            │    │ tax.py            │    │ Investment   │
│ /learn            │    │ learnApi          │    │ books.py          │    │ BookRec.     │
└──────────────────┘    └──────────────────┘    └──────────────────┘    └──────────────┘
```

### Analytics Indicator Data Flow (Phase 3 §9)

```
FMP Historical API ──→ /api/v1/analytics/ohlcv/{ticker}
                              │
                              ▼
                     analytics_service.py
                     ├── compute_sma(bars, period)      → append to OHLCV response
                     ├── compute_ema(bars, period)
                     ├── compute_bollinger(bars, period, std)
                     ├── compute_rsi(bars, period)
                     ├── compute_macd(bars, fast, slow, signal)
                     ├── compute_stochastic(bars, k, d, smooth)
                     ├── compute_atr(bars, period)
                     ├── compute_adx(bars, period)
                     ├── compute_obv(bars)
                     ├── compute_vwap(bars)
                     ├── compute_cci(bars, period)
                     ├── compute_williams_r(bars, period)
                     ├── compute_roc(bars, period)
                     └── compute_mfi(bars, period)
                              │
                              ▼
                     Frontend Recharts ComposedChart
```

### Broker Data Flow (Phase 3 §3)

```
User action ──→ /api/v1/broker/*
                     │
                     ▼
              broker_adapter.py (ABC)
              ├── SnapTradeAdapter ──→ SnapTrade API ──→ Real brokerage
              └── PaperTradingAdapter ──→ paper_trading_engine.py
                                               │
                                               ▼
                                         PostgreSQL
                                         ├── paper_trading_accounts
                                         ├── paper_trading_positions
                                         └── paper_trading_orders
```

### News Signal Data Flow (Phase 3 §10)

```
/api/v1/news/signal/generate ──→ news_signal_service.py
                                       │
                                 ┌─────┴─────┐
                                 │            │
                                 ▼            ▼
                          DuckDuckGo    Claude/Grok API
                          (articles)    (AI reasoning)
                                 │            │
                                 └─────┬──────┘
                                       ▼
                              news_signal_cache (DB)
                                       │
                                       ▼
                              Frontend News page
                              ├── Market News tab
                              ├── AI Signals tab
                              └── Alerts tab
```

---

## Frontend Data Structures (Next.js v5.0)

### Client-Side State (Zustand)

**AuthStore:**
```typescript
interface AuthState {
  token: string | null;           // JWT access token
  user: User | null;              // Current user object
  isAuthenticated: boolean;       // Auth status computed from token
  isLoading: boolean;             // Auth operations loading state
  login: (email, password) => Promise<void>;
  logout: () => void;
  register: (data) => Promise<void>;
}
```

**User Object:**
```typescript
interface User {
  id: number;
  email: string;
  username: string;
  first_name?: string;
  last_name?: string;
  role: 'user' | 'premium_user' | 'analyst' | 'admin' | 'super_admin';
  is_verified: boolean;
  totp_enabled: boolean;
  risk_tolerance: 'CONSERVATIVE' | 'MODERATE' | 'AGGRESSIVE';
  default_capital: number;
  created_at: string;
}
```

### Local Storage Data

**Watchlist (localStorage key: 'watchlist'):**
```typescript
interface WatchlistItem {
  id: string;                    // UUID generated client-side
  symbol: string;                // Stock ticker (uppercase)
  name: string;                  // Company name
  addedAt: string;               // ISO 8601 timestamp
  alertPrice?: number;           // Price alert threshold
  alertType?: 'above' | 'below'; // Alert direction
}
// Stored as: JSON.stringify(WatchlistItem[])
```

**Theme Preference (localStorage key: 'theme'):**
```typescript
type Theme = 'light' | 'dark' | 'system';
```

### API Response Types

**Portfolio List Response:**
```typescript
interface PortfolioListResponse {
  portfolios: Portfolio[];
  total_count: number;
}

interface Portfolio {
  id: number;
  name: string;
  description?: string;
  capital: number;
  current_value: number;
  total_gain_loss: number;
  total_gain_loss_percent: number;
  holdings_count: number;
  created_at: string;
  updated_at: string;
}
```

**Deep Analysis Response:**
```typescript
interface DeepAnalysisResponse {
  symbol: string;
  action: 'STRONG_BUY' | 'BUY' | 'HOLD' | 'SELL' | 'STRONG_SELL';
  overall_score: number;         // -1.0 to 1.0
  overall_confidence: number;    // 0-100
  target_price: number;
  stop_loss_price: number;
  analysis: {
    fundamental: FundamentalAnalysis;
    technical: TechnicalAnalysis;
    sentiment: SentimentAnalysis;
  };
  disclaimer: string;
  from_cache: boolean;
  analysis_duration_ms: number;
}

interface FundamentalAnalysis {
  verdict: string;
  confidence: number;
  upside_potential: number;
  current_price: number;
  dcf_value?: number;            // Our calculated DCF (handles negative FCF)
  fmp_dcf_value?: number;        // FMP institutional DCF
  ddm_value?: number;
  comparable_value?: number;
  residual_income_value?: number;
  intrinsic_value?: number;
  ratios: Record<string, number>; // 30+ ratios including pe, pb, roe, roic, etc.
  company_rating?: string;        // FMP rating (A++ to F)
  analyst_target?: number;
  summary?: string;
}

interface TechnicalAnalysis {
  signal_label: 'strong_buy' | 'buy' | 'neutral' | 'sell' | 'strong_sell';
  composite_signal: number;      // -1 to +1
  trend: 'bullish' | 'bearish' | 'neutral';
  trend_strength: number;        // 0-1
  indicators: Record<string, number>;  // rsi, macd, sma_20, etc.
  support_levels?: number[];
  resistance_levels?: number[];
  patterns?: string[];
  summary?: string;
}

interface SentimentAnalysis {
  overall_sentiment: 'POSITIVE' | 'NEUTRAL' | 'NEGATIVE';
  sentiment_score?: number;
  news_sentiment?: number;
  social_sentiment?: number;
  key_topics?: string[];
  recent_headlines?: { title: string; source?: string }[];
  summary?: string;
}

interface AICommitteeResponse {
  transcript: Array<{
    speaker: string;              // 'Fundamental Analyst' | 'Technical Analyst' | 'Risk Manager' | 'Director'
    message: string;
  }>;
  opinions: {
    fundamental: AgentOpinion;
    technical: AgentOpinion;
    risk: AgentOpinion;
  };
  recommendation: 'BUY' | 'HOLD' | 'SELL';
  confidence: number;             // 0-100
  key_factors: string[];
  risks: string[];
  rationale: string;
}

interface AgentOpinion {
  agent: string;
  stance: 'STRONG_BUY' | 'BUY' | 'HOLD' | 'SELL' | 'STRONG_SELL' | 'ABSTAIN' | 'CAUTION';
  confidence: number;             // 0-100
  reasoning: string;
  error?: string;                 // If agent failed
}
```

**Market Quote Response:**
```typescript
interface QuoteResponse {
  quote: {
    symbol: string;
    price: number;
    change: number;
    changePercent: number;
    volume: number;
    previousClose: number;
    open: number;
    high: number;
    low: number;
    marketCap?: number;
    peRatio?: number;
  };
}
```

**Billing Response Types:**
```typescript
interface SubscriptionResponse {
  subscription: {
    tier_id: number;
    tier_name: string;
    status: 'active' | 'cancelled' | 'past_due' | 'trialing';
    current_period_end: string;
    cancel_at_period_end: boolean;
  } | null;
}

interface TierResponse {
  tiers: {
    id: number;
    name: string;
    price_monthly: number;
    price_yearly: number;
    features: string[];
    analyses_per_day: number;
    api_access: boolean;
    priority_support: boolean;
  }[];
}

interface CreditsResponse {
  credits: {
    balance: number;
    lifetime_purchased: number;
    lifetime_used: number;
  };
}

interface UsageResponse {
  usage: {
    date: string;
    analyses_count: number;
    credits_used: number;
  }[];
  summary: {
    total_analyses: number;
    total_credits_used: number;
    period_start: string;
    period_end: string;
  };
}

interface InvoicesResponse {
  invoices: {
    id: string;
    amount: number;
    status: 'paid' | 'pending' | 'failed';
    created_at: string;
    period_start: string;
    period_end: string;
    invoice_pdf?: string;
  }[];
}
```

**Order History Response:**
```typescript
interface OrderHistoryResponse {
  orders: {
    id: string;
    symbol: string;
    side: 'buy' | 'sell';
    quantity: number;
    price: number;
    status: 'filled' | 'pending' | 'cancelled' | 'rejected';
    timestamp: string;
    orderType: 'market' | 'limit';
  }[];
}

interface BrokerStatusResponse {
  connected: boolean;
  provider: 'snaptrade' | 'paper';
  account?: {
    equity: number;
    buying_power: number;
    cash: number;
  };
  lastSync?: string;
}
```

### Chart Data Structures

**SPY Chart Data:**
```typescript
interface SPYChartData {
  date: string;     // YYYY-MM-DD
  value: number;    // Closing price
  ma20?: number;    // 20-day moving average
}
```

**Price History Data (Candlestick):**
```typescript
interface PriceHistoryData {
  date: string;     // YYYY-MM-DD
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}
```

**Sector Data:**
```typescript
interface SectorData {
  name: string;           // Sector name
  value: number;          // Performance percentage
}
```

### Error Response Format

```typescript
interface APIError {
  detail: string;
  status_code?: number;
  field_errors?: Record<string, string[]>;
}
```

---

## Related External Data Sources

| Source | Data | Update Frequency | API/Method |
|--------|------|------------------|------------|
| **FMP (Primary)** | Stock quotes, DCF, ratings, financials, historical prices | Real-time | REST API (300 req/min) |
| **Polygon (Secondary)** | Ticker overview, market cap, company info, snapshots | Real-time | REST API |
| **Tiingo (Tertiary)** | EOD prices, daily fundamentals, financial statements | Daily | REST API |
| yfinance (Fallback) | Stock prices, fundamentals | Real-time/15min delayed | Python SDK |
| **Claude API** | AI Professor educational content | On-demand | Anthropic API |
| **Grok API (Fallback)** | AI Professor fallback | On-demand | XAI API |
| DuckDuckGo | News articles | On-demand | duckduckgo-search |
| Reddit (future) | Social sentiment | Hourly | PRAW API |
| SEC EDGAR | Filings, 13F | Daily | sec-edgar-api |

---

## AI Agent Data Structures

### AI Committee Response

The AI Committee feature uses multi-agent debate for investment recommendations:

```python
@dataclass
class CommitteeDebate:
    """AI Committee debate result structure."""
    transcript: List[Dict]         # [{speaker, message}, ...]
    opinions: Dict[str, AgentOpinion]  # {fundamental, technical, risk}
    recommendation: str            # BUY, SELL, HOLD
    confidence: float              # 0-100
    key_factors: List[str]         # Supporting factors
    risks: List[str]               # Identified risks
    rationale: str                 # Summary rationale
```

**Agent Opinion Structure:**
```python
interface AgentOpinion:
    agent: str                     # Agent name
    stance: str                    # STRONG_BUY, BUY, HOLD, SELL, STRONG_SELL
    confidence: float              # 0-100
    reasoning: str                 # Detailed reasoning
```

### FundamentalAnalysis Model

```python
@dataclass
class FundamentalAnalysis:
    ticker: str
    current_price: float
    intrinsic_value: float
    dcf_value: Optional[float]         # Our calculated DCF
    fmp_dcf_value: Optional[float]     # FMP institutional DCF
    ddm_value: Optional[float]         # Dividend Discount Model
    comparable_value: Optional[float]  # Peer comparison
    residual_income_value: Optional[float]  # Residual income model
    ratios: Dict[str, float]           # 30+ financial ratios
    confidence: float                  # 0-100
    undervalued: bool
    upside_potential: float            # (intrinsic - current) / current
    verdict: str                       # STRONG_BUY, BUY, HOLD, SELL, STRONG_SELL
    errors: List[str]
    company_rating: Optional[str]      # FMP rating (A++, A+, A, etc.)
    rating_recommendation: Optional[str]  # Strong Buy, Buy, Hold, Sell
    analyst_target: Optional[float]
    analyst_count: Optional[int]
```

### TechnicalAnalysis Model

```python
@dataclass
class TechnicalAnalysis:
    ticker: str
    current_price: float
    composite_signal: float        # -1 to +1 (sell to buy)
    signal_label: str              # strong_buy, buy, neutral, sell, strong_sell
    trend: str                     # bullish, bearish, neutral
    trend_strength: float          # 0-1
    indicators: Dict[str, float]   # {rsi, macd, sma_20, ema_12, etc.}
    signals: List[TechnicalSignal]
    support_levels: List[float]
    resistance_levels: List[float]
    patterns: List[str]            # Detected chart patterns
```

---


---

## Appendix: Additional Database Tables

> Auto-generated from SQLAlchemy model files. Supplements the main [Data Dictionary](data_dictionary.md).

---

## Billing & Subscriptions

### Table: `subscription_tiers`

**Description:** Admin-managed subscription tier configuration defining pricing and feature access levels.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| tier_id | INTEGER | NO | autoincrement | Primary key |
| name | VARCHAR(50) | NO | — | Tier name (e.g. "Free", "Starter", "Professional", "Enterprise") |
| description | TEXT | YES | NULL | Tier description |
| price_monthly | NUMERIC(12,2) | NO | 0.0 | Monthly price in USD |
| price_yearly | NUMERIC(12,2) | YES | NULL | Yearly price in USD (discounted) |
| stripe_price_id_monthly | VARCHAR(255) | YES | NULL | Stripe price ID for monthly billing |
| stripe_price_id_yearly | VARCHAR(255) | YES | NULL | Stripe price ID for yearly billing |
| max_analyses_per_week | INTEGER | YES | 1 | Max analyses per week (-1 = unlimited) |
| max_portfolios | INTEGER | YES | 1 | Max portfolios allowed |
| max_watchlist_items | INTEGER | YES | 10 | Max watchlist items allowed |
| paper_trading_enabled | BOOLEAN | YES | FALSE | Whether paper trading is available |
| live_trading_enabled | BOOLEAN | YES | FALSE | Whether live trading is available |
| api_access_enabled | BOOLEAN | YES | FALSE | Whether API access is available |
| advanced_analytics_enabled | BOOLEAN | YES | FALSE | Whether advanced analytics are available |
| priority_support | BOOLEAN | YES | FALSE | Whether priority support is included |
| features | JSON | YES | {} | Full features JSON for extensibility |
| display_order | INTEGER | YES | 0 | Display ordering in UI |
| badge_text | VARCHAR(50) | YES | NULL | Badge label (e.g. "Most Popular") |
| is_highlighted | BOOLEAN | YES | FALSE | Whether tier is highlighted in pricing page |
| is_active | BOOLEAN | YES | TRUE | Whether tier is currently active |
| is_public | BOOLEAN | YES | TRUE | Whether tier is shown on pricing page |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `subscriptions`

**Description:** User subscription record linking a user to a subscription tier with billing cycle tracking.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| subscription_id | INTEGER | NO | autoincrement | Primary key |
| user_id | INTEGER | NO | — | FK → users.id (CASCADE delete) — unique per user |
| tier_id | INTEGER | NO | — | FK → subscription_tiers.tier_id |
| stripe_subscription_id | VARCHAR(255) | YES | NULL | Stripe subscription ID (unique) |
| stripe_customer_id | VARCHAR(255) | YES | NULL | Stripe customer ID |
| status | VARCHAR(50) | YES | 'active' | Status: active, trialing, past_due, cancelled, paused |
| billing_cycle | VARCHAR(20) | YES | 'monthly' | Billing cycle: monthly, yearly |
| current_period_start | DATETIME | YES | NULL | Current billing period start |
| current_period_end | DATETIME | YES | NULL | Current billing period end |
| trial_start | DATETIME | YES | NULL | Trial period start |
| trial_end | DATETIME | YES | NULL | Trial period end |
| is_trial | BOOLEAN | YES | FALSE | Whether subscription is in trial |
| cancel_at_period_end | BOOLEAN | YES | FALSE | Whether subscription cancels at period end |
| cancelled_at | DATETIME | YES | NULL | When subscription was cancelled |
| cancellation_reason | TEXT | YES | NULL | Reason for cancellation |
| analyses_used_this_week | INTEGER | YES | 0 | Number of analyses used in current week |
| week_reset_at | DATETIME | YES | utc_now | When weekly analysis counter resets |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `compute_credits`

**Description:** User compute credit balance. Credits are consumed on profitable trades ($1 per $10 profit).
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| credit_id | INTEGER | NO | autoincrement | Primary key |
| user_id | INTEGER | NO | — | FK → users.id (CASCADE delete) — unique per user |
| balance | NUMERIC(14,2) | YES | 0.0 | Current credit balance in USD |
| lifetime_purchased | NUMERIC(14,2) | YES | 0.0 | Total credits ever purchased |
| lifetime_consumed | NUMERIC(14,2) | YES | 0.0 | Total credits ever consumed |
| lifetime_bonus | NUMERIC(14,2) | YES | 0.0 | Total bonus credits received |
| last_purchase_at | DATETIME | YES | NULL | Timestamp of last purchase |
| last_consumed_at | DATETIME | YES | NULL | Timestamp of last consumption |
| low_balance_threshold | NUMERIC(12,2) | YES | 5.0 | Low balance warning threshold in USD |
| low_balance_notified_at | DATETIME | YES | NULL | When low balance notification was sent |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `credit_transactions`

**Description:** Individual credit transaction log (deduction, purchase, bonus, refund) for audit trail.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| transaction_id | INTEGER | NO | autoincrement | Primary key |
| credit_id | INTEGER | NO | — | FK → compute_credits.credit_id (CASCADE delete) |
| user_id | INTEGER | NO | — | FK → users.id |
| transaction_type | VARCHAR(50) | NO | — | Type: deduction, purchase, bonus, refund, adjustment |
| amount | NUMERIC(14,2) | NO | — | Transaction amount (always positive; type determines direction) |
| balance_before | NUMERIC(14,2) | NO | — | Credit balance before transaction |
| balance_after | NUMERIC(14,2) | NO | — | Credit balance after transaction |
| trade_id | INTEGER | YES | NULL | Reference to related trade (for deductions) |
| trade_profit | NUMERIC(14,2) | YES | NULL | Profit that triggered the deduction |
| credit_rate | NUMERIC(8,4) | YES | NULL | Rate used (e.g. 0.10 = $1 per $10 profit) |
| purchase_id | INTEGER | YES | NULL | FK → credit_purchases.purchase_id |
| description | VARCHAR(255) | YES | NULL | Human-readable transaction description |
| extra_data | JSON | YES | {} | Additional metadata |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |

---

### Table: `credit_purchases`

**Description:** One-time credit purchase transactions via Stripe.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| purchase_id | INTEGER | NO | autoincrement | Primary key |
| user_id | INTEGER | NO | — | FK → users.id |
| credit_id | INTEGER | NO | — | FK → compute_credits.credit_id |
| stripe_payment_intent_id | VARCHAR(255) | YES | NULL | Stripe PaymentIntent ID (unique) |
| stripe_charge_id | VARCHAR(255) | YES | NULL | Stripe charge ID |
| credits_amount | NUMERIC(12,2) | NO | — | Number of credits purchased |
| amount_paid | NUMERIC(12,2) | NO | — | USD amount paid |
| discount_amount | NUMERIC(12,2) | YES | 0.0 | Discount applied |
| status | VARCHAR(50) | YES | 'pending' | Status: pending, completed, failed, refunded |
| payment_method | VARCHAR(100) | YES | NULL | Payment method type (card, bank_transfer) |
| receipt_url | VARCHAR(500) | YES | NULL | URL to payment receipt |
| completed_at | DATETIME | YES | NULL | When purchase was completed |
| refunded_at | DATETIME | YES | NULL | When purchase was refunded |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `payments`

**Description:** Subscription and one-time payment transactions with full Stripe integration and dispute tracking.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| payment_id | INTEGER | NO | autoincrement | Primary key |
| subscription_id | INTEGER | YES | NULL | FK → subscriptions.subscription_id |
| credit_purchase_id | INTEGER | YES | NULL | FK → credit_purchases.purchase_id |
| user_id | INTEGER | NO | — | FK → users.id |
| payment_type | VARCHAR(50) | YES | 'subscription' | Type: subscription, credit_purchase, one_time |
| stripe_payment_intent_id | VARCHAR(255) | YES | NULL | Stripe PaymentIntent ID (unique) |
| stripe_invoice_id | VARCHAR(255) | YES | NULL | Stripe Invoice ID (unique) |
| stripe_charge_id | VARCHAR(255) | YES | NULL | Stripe charge ID |
| invoice_number | VARCHAR(50) | YES | NULL | Internal invoice number (unique) |
| invoice_pdf_url | VARCHAR(500) | YES | NULL | URL to invoice PDF |
| hosted_invoice_url | VARCHAR(500) | YES | NULL | Stripe hosted invoice URL |
| amount | NUMERIC(12,2) | NO | — | Final amount charged in USD |
| subtotal | NUMERIC(12,2) | NO | — | Subtotal before discounts |
| discount_amount | NUMERIC(12,2) | YES | 0.0 | Discount amount applied |
| tax_amount | NUMERIC(12,2) | YES | 0.0 | Tax amount |
| currency | VARCHAR(3) | YES | 'usd' | Currency code |
| billing_period_start | DATETIME | NO | — | Billing period start |
| billing_period_end | DATETIME | NO | — | Billing period end |
| status | VARCHAR(50) | YES | 'pending' | Status: pending, succeeded, failed, refunded, partially_refunded |
| failure_reason | VARCHAR(255) | YES | NULL | Reason for payment failure |
| payment_method_type | VARCHAR(50) | YES | NULL | Payment method type (card, bank_transfer) |
| payment_method_last4 | VARCHAR(4) | YES | NULL | Last 4 digits of payment card |
| payment_method_brand | VARCHAR(50) | YES | NULL | Card brand (visa, mastercard) |
| paid_at | DATETIME | YES | NULL | When payment was received |
| refunded_at | DATETIME | YES | NULL | When payment was refunded |
| refund_amount | NUMERIC(12,2) | YES | 0.0 | Refunded amount |
| refund_reason | VARCHAR(255) | YES | NULL | Reason for refund |
| dispute_id | VARCHAR(255) | YES | NULL | Stripe dispute ID |
| dispute_status | VARCHAR(50) | YES | NULL | Dispute status (warning_needs_response, needs_response, won, lost) |
| dispute_reason | VARCHAR(100) | YES | NULL | Dispute reason (duplicate, fraudulent, etc.) |
| dispute_created_at | DATETIME | YES | NULL | When dispute was created |
| dispute_evidence_due_by | DATETIME | YES | NULL | Deadline for dispute evidence |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `promotional_discounts`

**Description:** Admin-managed promotional discount codes (percentage or fixed amount) with usage limits.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| discount_id | INTEGER | NO | autoincrement | Primary key |
| code | VARCHAR(50) | NO | — | Discount code (unique, e.g. "LAUNCH20") |
| description | VARCHAR(255) | YES | NULL | Description of the promotion |
| discount_type | VARCHAR(20) | NO | — | Type: percentage, fixed |
| discount_value | NUMERIC(12,2) | NO | — | Value (e.g. 20 for 20% or 10.00 for $10 off) |
| applies_to | VARCHAR(50) | YES | 'subscription' | Applies to: subscription, credits, all |
| tier_id | INTEGER | YES | NULL | FK → subscription_tiers.tier_id (NULL = all tiers) |
| min_purchase | NUMERIC(12,2) | YES | NULL | Minimum purchase amount to qualify |
| stripe_coupon_id | VARCHAR(255) | YES | NULL | Stripe coupon ID |
| duration | VARCHAR(20) | YES | 'once' | Duration: once, repeating, forever |
| duration_months | INTEGER | YES | NULL | Duration in months (for 'repeating') |
| max_redemptions | INTEGER | YES | NULL | Max total redemptions (NULL = unlimited) |
| times_redeemed | INTEGER | YES | 0 | Times code has been redeemed |
| max_per_user | INTEGER | YES | 1 | Max redemptions per user |
| valid_from | DATETIME | NO | utc_now | Start of validity window |
| valid_until | DATETIME | NO | — | End of validity window |
| is_active | BOOLEAN | YES | TRUE | Whether discount is currently active |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |
| created_by | INTEGER | YES | NULL | FK → users.id — admin who created |

---

### Table: `discount_applications`

**Description:** Record of discount code usage tracking which discounts were applied to which subscriptions/payments.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| application_id | INTEGER | NO | autoincrement | Primary key |
| discount_id | INTEGER | NO | — | FK → promotional_discounts.discount_id |
| user_id | INTEGER | NO | — | FK → users.id |
| subscription_id | INTEGER | YES | NULL | FK → subscriptions.subscription_id |
| payment_id | INTEGER | YES | NULL | FK → payments.payment_id |
| discount_amount | NUMERIC(12,2) | NO | — | Actual amount discounted |
| original_amount | NUMERIC(12,2) | NO | — | Original price before discount |
| applied_at | DATETIME | YES | utc_now | When discount was applied |

---

### Table: `billing_metrics`

**Description:** Aggregated billing metrics (daily/monthly) for admin dashboard reporting.
**Source Model:** `src/database/billing_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| metric_id | INTEGER | NO | autoincrement | Primary key |
| period_type | VARCHAR(20) | NO | — | Aggregation period: daily, monthly |
| period_start | DATETIME | NO | — | Period start timestamp |
| period_end | DATETIME | NO | — | Period end timestamp |
| mrr | NUMERIC(14,2) | YES | 0.0 | Monthly Recurring Revenue |
| arr | NUMERIC(14,2) | YES | 0.0 | Annual Recurring Revenue |
| total_revenue | NUMERIC(14,2) | YES | 0.0 | All revenue including credits |
| subscription_revenue | NUMERIC(14,2) | YES | 0.0 | Revenue from subscriptions |
| credit_revenue | NUMERIC(14,2) | YES | 0.0 | Revenue from credit purchases |
| total_subscriptions | INTEGER | YES | 0 | Total subscription count |
| active_subscriptions | INTEGER | YES | 0 | Active subscriptions count |
| trialing_subscriptions | INTEGER | YES | 0 | Trialing subscriptions count |
| new_subscriptions | INTEGER | YES | 0 | New subscriptions in period |
| cancelled_subscriptions | INTEGER | YES | 0 | Cancelled subscriptions in period |
| churned_subscriptions | INTEGER | YES | 0 | Churned subscriptions in period |
| churn_rate | FLOAT | YES | 0.0 | Churn rate percentage |
| conversion_rate | FLOAT | YES | 0.0 | Trial-to-paid conversion rate |
| credits_sold | NUMERIC(14,2) | YES | 0.0 | Credits sold in period |
| credits_consumed | NUMERIC(14,2) | YES | 0.0 | Credits consumed in period |
| avg_credit_balance | NUMERIC(14,2) | YES | 0.0 | Average credit balance |
| tier_breakdown | JSON | YES | {} | Subscriber count per tier |
| total_customers | INTEGER | YES | 0 | Total customer count |
| paying_customers | INTEGER | YES | 0 | Paying customer count |
| avg_revenue_per_user | NUMERIC(12,2) | YES | 0.0 | ARPU |
| customer_lifetime_value | NUMERIC(12,2) | YES | 0.0 | Estimated customer LTV |
| calculated_at | DATETIME | YES | utc_now | When metrics were calculated |

---

## Admin & Platform Config

### Table: `system_alerts`

**Description:** System-wide alerts created by admins, displayed on dashboard and optionally to targeted users.
**Source Model:** `src/database/admin_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| title | VARCHAR(200) | NO | — | Alert title |
| message | TEXT | NO | — | Alert message body |
| severity | VARCHAR(20) | NO | 'info' | Severity: info, warning, error, critical |
| is_active | BOOLEAN | NO | TRUE | Whether alert is currently active |
| created_by | VARCHAR(100) | NO | — | Admin who created the alert |
| target_users | JSON | YES | NULL | List of target user IDs (NULL = all users) |
| created_at | DATETIME(tz) | NO | utc_now | Record creation timestamp |

---

### Table: `platform_config`

**Description:** Key-value configuration store for platform settings and feature flags.
**Source Model:** `src/database/admin_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| key | VARCHAR(100) | NO | — | Configuration key (unique, indexed) |
| value | TEXT | NO | — | Configuration value |
| category | VARCHAR(50) | NO | 'system' | Category: feature_flag, system, ui, integration |
| description | VARCHAR(300) | YES | NULL | Description of the setting |
| created_at | DATETIME(tz) | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME(tz) | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `announcement_banners`

**Description:** Announcement banners displayed at the top of the app for all users.
**Source Model:** `src/database/admin_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| message | VARCHAR(500) | NO | — | Banner message text |
| banner_type | VARCHAR(20) | NO | 'info' | Type: info, warning, success, maintenance |
| link_url | VARCHAR(500) | YES | NULL | Optional link URL |
| link_text | VARCHAR(100) | YES | NULL | Optional link display text |
| is_active | BOOLEAN | NO | TRUE | Whether banner is currently displayed |
| created_by | VARCHAR(100) | NO | — | Admin who created the banner |
| created_at | DATETIME(tz) | NO | utc_now | Record creation timestamp |

---

## AI & LLM Service

### Table: `ai_responses`

**Description:** Stores AI provider responses for compliance, cost tracking, and analytics. Retained 7 years per FINRA Rule 4511.
**Source Model:** `src/database/ai_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| response_id | INTEGER | NO | autoincrement | Primary key |
| provider | ENUM(AIProvider) | NO | — | AI provider: gemini, claude, grok |
| model | VARCHAR(100) | NO | — | Model identifier (e.g. "claude-3-opus") |
| request_type | ENUM(AIRequestType) | NO | — | Request type: analysis, chat, investment_analysis, etc. |
| prompt_hash | VARCHAR(64) | YES | NULL | SHA-256 hash of prompt (for deduplication) |
| prompt_preview | TEXT | YES | NULL | First 500 chars of prompt for debugging |
| response_content | TEXT | YES | NULL | Raw response content |
| response_parsed | JSON | YES | NULL | Structured/parsed response |
| success | BOOLEAN | NO | TRUE | Whether the request succeeded |
| error_message | TEXT | YES | NULL | Error message if request failed |
| was_fallback | BOOLEAN | YES | FALSE | Whether fallback provider was used |
| fallback_reason | VARCHAR(255) | YES | NULL | Reason for using fallback |
| latency_ms | INTEGER | YES | NULL | Response time in milliseconds |
| input_tokens | INTEGER | YES | NULL | Input token count |
| output_tokens | INTEGER | YES | NULL | Output token count |
| total_tokens | INTEGER | YES | NULL | Total token count |
| estimated_cost_usd | FLOAT | YES | NULL | Estimated API cost in USD |
| user_id | INTEGER | YES | NULL | FK → users.id (SET NULL on delete) |
| session_id | VARCHAR(64) | YES | NULL | User session identifier |
| created_at | DATETIME(tz) | NO | utc_now | Record creation timestamp |

---

### Table: `ai_provider_config`

**Description:** AI provider configuration at app-wide or per-user scope.
**Source Model:** `src/database/ai_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| config_id | INTEGER | NO | autoincrement | Primary key |
| scope | VARCHAR(50) | NO | 'app' | Config scope: 'app' (global) or user-specific |
| user_id | INTEGER | YES | NULL | FK → users.id (CASCADE delete) — NULL for app scope |
| primary_provider | ENUM(AIProvider) | NO | CLAUDE | Primary AI provider |
| fallback_provider | ENUM(AIProvider) | YES | GROK | Fallback AI provider |
| fallback_enabled | BOOLEAN | NO | TRUE | Whether fallback is enabled |
| max_tokens | INTEGER | YES | 4000 | Maximum tokens per request |
| temperature | FLOAT | YES | 0.7 | LLM temperature parameter |
| created_at | DATETIME(tz) | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME(tz) | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `compliance_audit_logs`

**Description:** Immutable compliance audit log for regulatory requirements (FINRA 4511, SEC 17a-4, MiFID II).
**Source Model:** `src/database/ai_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| event_type | ENUM(ComplianceEventType) | NO | — | Event type (user_login, trade_execution, ai_recommendation, etc.) |
| category | ENUM(ComplianceCategory) | NO | — | Category: authentication, trading, suitability, disclosure, ai_usage, data_access, settings, system |
| severity | VARCHAR(20) | YES | 'info' | Severity: info, warning, critical |
| actor_type | VARCHAR(50) | NO | — | Actor type: user, system, ai |
| actor_id | VARCHAR(100) | NO | — | Actor identifier |
| resource_type | VARCHAR(100) | YES | NULL | Affected resource type (portfolio, order, recommendation) |
| resource_id | VARCHAR(100) | YES | NULL | Affected resource identifier |
| details | JSON | YES | NULL | Event details as JSON |
| integrity_hash | VARCHAR(64) | YES | NULL | SHA-256 integrity verification hash |
| requires_reporting | BOOLEAN | YES | FALSE | Whether event requires regulatory reporting |
| reported_at | DATETIME | YES | NULL | When event was reported to regulator |
| created_at | DATETIME(tz) | NO | utc_now | Immutable creation timestamp |

---

### Table: `llm_response_cache`

**Description:** Unified cache for all LLM responses across providers. Identical queries served from cache to save API credits.
**Source Model:** `src/database/ai_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| prompt_hash | VARCHAR(64) | NO | — | SHA-256 hash of the prompt |
| feature_type | VARCHAR(50) | NO | — | Feature type (ai_professor, ai_committee, sentiment_analysis, etc.) |
| context_hash | VARCHAR(64) | YES | NULL | Hash of additional context |
| prompt_text | TEXT | YES | NULL | Original prompt text (for debugging/audit) |
| response_text | TEXT | NO | — | Cached response text |
| response_structured | JSON | YES | NULL | Structured/parsed response |
| provider_used | VARCHAR(20) | NO | — | Provider: gemini, claude, grok |
| model_used | VARCHAR(100) | NO | — | Model identifier |
| latency_ms | INTEGER | YES | NULL | Original response latency in milliseconds |
| prompt_tokens | INTEGER | YES | NULL | Prompt token count |
| completion_tokens | INTEGER | YES | NULL | Completion token count |
| total_tokens | INTEGER | YES | NULL | Total token count |
| estimated_cost_usd | FLOAT | YES | NULL | Estimated cost in USD |
| cache_ttl_seconds | INTEGER | NO | 86400 | Cache time-to-live in seconds |
| hit_count | INTEGER | NO | 0 | Number of cache hits |
| created_at | DATETIME(tz) | NO | utc_now | Record creation timestamp |
| expires_at | DATETIME(tz) | NO | — | Cache expiry timestamp |
| last_accessed_at | DATETIME(tz) | YES | utc_now | Last cache access timestamp |

---

### Table: `llm_provider_health_logs`

**Description:** Tracks health of each LLM provider for monitoring and circuit breaker decisions.
**Source Model:** `src/database/ai_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| provider_name | VARCHAR(20) | NO | — | Provider: gemini, claude, grok |
| model | VARCHAR(100) | YES | NULL | Model identifier |
| is_success | BOOLEAN | NO | — | Whether the call succeeded |
| latency_ms | INTEGER | YES | NULL | Response latency in milliseconds |
| error_type | VARCHAR(50) | YES | NULL | Error type: timeout, rate_limit, auth, server_error |
| error_message | TEXT | YES | NULL | Error message details |
| tokens_used | INTEGER | YES | NULL | Tokens consumed by the call |
| recorded_at | DATETIME(tz) | NO | utc_now | Timestamp of the health check record |

---

## Custom Strategies & KPIs

### Table: `kpi_definitions`

**Description:** Registry of all selectable KPI metrics for custom strategy creation.
**Source Model:** `src/database/custom_strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| name | VARCHAR(100) | NO | — | Human-readable KPI name |
| key | VARCHAR(50) | NO | — | Unique KPI key identifier (indexed) |
| category | ENUM(KPICategory) | NO | — | Category: fundamental, technical, risk, sentiment, growth, valuation |
| description | TEXT | YES | NULL | KPI description |
| unit | VARCHAR(30) | YES | NULL | Unit of measure: ratio, percentage, dollars, score |
| default_operator | VARCHAR(10) | YES | '<' | Default comparison operator |
| default_threshold | FLOAT | YES | NULL | Default threshold value |
| min_value | FLOAT | YES | NULL | Minimum valid value |
| max_value | FLOAT | YES | NULL | Maximum valid value |
| data_source | VARCHAR(30) | YES | 'fmp' | Data source: fmp, calculated, yfinance |
| is_active | BOOLEAN | YES | TRUE | Whether KPI is available for selection |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |

---

### Table: `custom_strategies`

**Description:** User-created investment strategies with KPI-based screening criteria.
**Source Model:** `src/database/custom_strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| user_id | INTEGER | NO | — | FK → users.id |
| name | VARCHAR(100) | NO | — | Strategy name (unique per user) |
| slug | VARCHAR(120) | NO | — | URL-friendly slug (indexed) |
| description | VARCHAR(500) | YES | NULL | Strategy description |
| risk_level | INTEGER | NO | — | Risk level 1–10 (CHECK constraint) |
| time_horizon | VARCHAR(20) | NO | — | Time horizon: short, medium, long |
| investment_category | VARCHAR(30) | NO | — | Category: growth, value, income, etc. |
| is_published | BOOLEAN | YES | FALSE | Whether strategy is published to community |
| is_approved | BOOLEAN | YES | TRUE | Admin moderation flag |
| used_count | INTEGER | YES | 0 | Number of times strategy has been used |
| is_deleted | BOOLEAN | YES | FALSE | Soft delete flag |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `strategy_kpi_selections`

**Description:** Pivot table linking a KPI to a custom strategy with operator and threshold.
**Source Model:** `src/database/custom_strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| strategy_id | INTEGER | NO | — | FK → custom_strategies.id (CASCADE delete) |
| kpi_id | INTEGER | NO | — | FK → kpi_definitions.id |
| operator | VARCHAR(10) | NO | — | Comparison operator: >, <, >=, <=, between, == |
| threshold_value | FLOAT | NO | — | Threshold value for comparison |
| threshold_value_upper | FLOAT | YES | NULL | Upper bound for "between" operator |
| priority | INTEGER | NO | — | Priority rank 1–4 (CHECK constraint) |

---

### Table: `strategy_book_recommendations`

**Description:** Book recommendations with Amazon affiliate links per strategy.
**Source Model:** `src/database/custom_strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| strategy_id | INTEGER | NO | — | Strategy ID (system or custom) |
| strategy_type | VARCHAR(10) | NO | 'system' | Strategy type: system, custom |
| title | VARCHAR(200) | NO | — | Book title |
| author | VARCHAR(100) | NO | — | Book author |
| description | VARCHAR(500) | YES | NULL | Book description |
| cover_image_url | VARCHAR(500) | YES | NULL | Cover image URL |
| amazon_affiliate_url | VARCHAR(500) | NO | — | Amazon affiliate link |
| amazon_asin | VARCHAR(20) | YES | NULL | Amazon ASIN identifier |
| display_order | INTEGER | YES | 1 | Display order within strategy |
| is_active | BOOLEAN | YES | TRUE | Whether recommendation is active |
| click_count | INTEGER | YES | 0 | Total click count |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |
| created_by | INTEGER | YES | NULL | FK → users.id — creator |

---

## Data Providers

### Table: `data_providers`

**Description:** Registry of supported data providers with priority, rate limits, and API configuration.
**Source Model:** `src/database/data_provider_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| name | ENUM(DataProviderName) | NO | — | Provider name: fmp, yfinance, alpaca, polygon, tiingo (unique) |
| display_name | VARCHAR(50) | NO | — | Human-readable provider name |
| is_enabled | BOOLEAN | YES | TRUE | Whether provider is currently enabled |
| priority | INTEGER | NO | 100 | Provider priority (lower = tried first) |
| requires_api_key | BOOLEAN | YES | TRUE | Whether an API key is required |
| api_key_env_var | VARCHAR(50) | YES | NULL | Environment variable name for API key |
| base_url | VARCHAR(200) | YES | NULL | Provider API base URL |
| rate_limit_rpm | INTEGER | YES | NULL | Rate limit in requests per minute |
| notes | TEXT | YES | NULL | Provider notes |
| created_at | DATETIME(tz) | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME(tz) | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `canonical_fields`

**Description:** Standardized field definitions used internally; every data provider maps to these.
**Source Model:** `src/database/data_provider_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| name | VARCHAR(60) | NO | — | Canonical field name (unique, indexed) |
| category | ENUM(FieldCategory) | NO | — | Category: profile, quote, valuation, fundamental, financial_health, dividend, growth, risk, analyst, meta |
| data_type | ENUM(FieldDataType) | NO | FLOAT | Python data type: float, int, str, bool, datetime, json |
| description | VARCHAR(200) | YES | NULL | Field description |
| unit | VARCHAR(20) | YES | NULL | Unit of measure (USD, %, ratio) |
| is_computed | BOOLEAN | YES | FALSE | Whether field is derived (not raw from provider) |
| created_at | DATETIME(tz) | YES | utc_now | Record creation timestamp |

---

### Table: `provider_field_mappings`

**Description:** Maps provider-specific field names to canonical fields with optional value transformations.
**Source Model:** `src/database/data_provider_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| provider_id | INTEGER | NO | — | FK → data_providers.id (CASCADE delete) |
| canonical_field_id | INTEGER | NO | — | FK → canonical_fields.id (CASCADE delete) |
| endpoint | VARCHAR(60) | NO | — | Provider API endpoint (e.g. "profile", "ratios") |
| provider_field | VARCHAR(100) | NO | — | Field name in provider response |
| priority | INTEGER | YES | 0 | Priority if same field in multiple endpoints (lower = preferred) |
| transform | VARCHAR(200) | YES | NULL | Optional transform expression (e.g. "value * 100") |
| fallback_field | VARCHAR(100) | YES | NULL | Alternate field name to try |
| notes | VARCHAR(200) | YES | NULL | Mapping notes |
| is_enabled | BOOLEAN | YES | TRUE | Whether mapping is active |
| created_at | DATETIME(tz) | YES | utc_now | Record creation timestamp |

---

## Operations & Monitoring

### Table: `operation_incidents`

**Description:** Detected incidents and anomalies in app operations (API errors, model drift, security concerns).
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| incident_id | INTEGER | NO | autoincrement | Primary key |
| title | VARCHAR(255) | NO | — | Incident title |
| description | TEXT | NO | — | Detailed incident description |
| severity | ENUM(IncidentSeverity) | NO | INFO | Severity: critical, high, medium, low, info |
| incident_type | VARCHAR(100) | NO | — | Type: api_error, model_drift, anomaly, security |
| affected_resource | VARCHAR(255) | YES | NULL | Affected resource (user ID, trade ID, model name) |
| affected_component | VARCHAR(100) | YES | NULL | Affected component: trading, analysis, auth, etc. |
| error_code | VARCHAR(50) | YES | NULL | Error code |
| log_entries | JSON | YES | [] | Associated log snippets |
| stack_trace | TEXT | YES | NULL | Stack trace if available |
| metrics | JSON | YES | {} | Relevant metrics at time of incident |
| is_resolved | BOOLEAN | YES | FALSE | Whether incident is resolved |
| resolution | TEXT | YES | NULL | Resolution description |
| resolved_at | DATETIME | YES | NULL | When incident was resolved |
| resolved_by | VARCHAR(100) | YES | NULL | Who resolved the incident |
| ai_analysis | TEXT | YES | NULL | AI-generated detailed analysis |
| ai_suggested_fix | TEXT | YES | NULL | AI-suggested fix |
| root_cause | TEXT | YES | NULL | Root cause analysis |
| detected_by | VARCHAR(100) | NO | 'system' | Who/what detected the incident |
| detected_at | DATETIME | NO | utc_now | When incident was detected |
| occurrence_count | INTEGER | YES | 1 | Number of occurrences |
| first_seen_at | DATETIME | YES | utc_now | First occurrence timestamp |
| last_seen_at | DATETIME | YES | utc_now | Last occurrence timestamp |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `performance_metrics`

**Description:** Aggregated performance metrics (daily/weekly/monthly) for model and system health trend analysis.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| metric_id | INTEGER | NO | autoincrement | Primary key |
| metric_date | DATETIME | NO | — | Date of the metric |
| metric_type | VARCHAR(50) | NO | — | Aggregation period: daily, weekly, monthly |
| asset_ticker | VARCHAR(10) | YES | NULL | Ticker (NULL = portfolio-wide) |
| strategy_name | VARCHAR(100) | YES | NULL | Strategy name |
| model_accuracy | FLOAT | YES | NULL | Model accuracy score |
| model_precision | FLOAT | YES | NULL | Model precision score |
| model_recall | FLOAT | YES | NULL | Model recall score |
| model_f1_score | FLOAT | YES | NULL | Model F1 score |
| predictions_made | INTEGER | YES | 0 | Total predictions made |
| correct_predictions | INTEGER | YES | 0 | Correct predictions count |
| trades_executed | INTEGER | YES | 0 | Trades executed in period |
| winning_trades | INTEGER | YES | 0 | Winning trades count |
| losing_trades | INTEGER | YES | 0 | Losing trades count |
| win_rate | FLOAT | YES | NULL | Win rate percentage |
| avg_profit | FLOAT | YES | NULL | Average profit per winning trade |
| avg_loss | FLOAT | YES | NULL | Average loss per losing trade |
| profit_factor | FLOAT | YES | NULL | Gross profit / gross loss |
| sharpe_ratio | FLOAT | YES | NULL | Risk-adjusted return ratio |
| max_drawdown | FLOAT | YES | NULL | Maximum drawdown |
| total_pnl | FLOAT | YES | NULL | Total profit & loss |
| api_calls | INTEGER | YES | 0 | API calls in period |
| api_errors | INTEGER | YES | 0 | API errors in period |
| api_avg_latency_ms | FLOAT | YES | NULL | Average API latency in ms |
| api_p95_latency_ms | FLOAT | YES | NULL | 95th percentile API latency in ms |
| has_drift | BOOLEAN | YES | FALSE | Whether model drift was detected |
| drift_score | FLOAT | YES | NULL | Drift score 0–1 (higher = more drift) |
| drift_details | JSON | YES | {} | Drift detection details |
| market_condition | VARCHAR(50) | YES | NULL | Market condition: bull, bear, sideways, volatile |
| vix_level | FLOAT | YES | NULL | VIX level at time of metric |
| market_return | FLOAT | YES | NULL | Market return in period |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `code_issues`

**Description:** Code quality issues and refactoring opportunities detected through static analysis and AI review.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| issue_id | INTEGER | NO | autoincrement | Primary key |
| issue_type | VARCHAR(100) | NO | — | Type: code_smell, performance, security, design |
| severity | ENUM(IncidentSeverity) | YES | MEDIUM | Severity: critical, high, medium, low, info |
| priority | INTEGER | YES | 5 | Priority 1–10 (higher = more important) |
| category | VARCHAR(100) | YES | NULL | Category: duplicate_code, long_method, n+1_query, etc. |
| file_path | VARCHAR(500) | NO | — | File path containing the issue |
| function_name | VARCHAR(255) | YES | NULL | Affected function name |
| class_name | VARCHAR(255) | YES | NULL | Affected class name |
| line_start | INTEGER | YES | NULL | Start line number |
| line_end | INTEGER | YES | NULL | End line number |
| title | VARCHAR(255) | NO | — | Issue title |
| description | TEXT | NO | — | Detailed issue description |
| code_snippet | TEXT | YES | NULL | Relevant code snippet |
| suggested_fix | TEXT | NO | — | AI-suggested fix description |
| suggested_code | TEXT | YES | NULL | Actual code suggestion |
| estimated_impact | VARCHAR(100) | YES | NULL | Impact: high, medium, low |
| estimated_effort_hours | FLOAT | YES | NULL | Estimated effort to fix in hours |
| complexity_before | INTEGER | YES | NULL | Cyclomatic complexity before fix |
| complexity_after | INTEGER | YES | NULL | Expected cyclomatic complexity after fix |
| is_fixed | BOOLEAN | YES | FALSE | Whether issue has been fixed |
| fixed_in_commit | VARCHAR(100) | YES | NULL | Commit hash where fix was applied |
| fixed_at | DATETIME | YES | NULL | When issue was fixed |
| fixed_by | VARCHAR(100) | YES | NULL | Who fixed the issue |
| detected_by | VARCHAR(100) | NO | 'ai_analyzer' | Detection source |
| detected_at | DATETIME | YES | utc_now | When issue was detected |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `feature_recommendations`

**Description:** AI-generated feature recommendations based on usage patterns and feedback.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| recommendation_id | INTEGER | NO | autoincrement | Primary key |
| title | VARCHAR(255) | NO | — | Recommendation title |
| description | TEXT | NO | — | Detailed description |
| business_case | TEXT | YES | NULL | Business case justification |
| user_story | TEXT | YES | NULL | User story ("As a user, I want to…") |
| category | VARCHAR(100) | YES | NULL | Category: trading, analysis, ui, reporting |
| target_persona | VARCHAR(100) | YES | NULL | Target persona: beginner, professional, admin |
| priority_score | FLOAT | YES | 5.0 | Priority score 0–10 |
| estimated_roi | FLOAT | YES | NULL | Expected revenue impact |
| estimated_effort_days | FLOAT | YES | NULL | Estimated development effort in days |
| estimated_dev_cost | FLOAT | YES | NULL | Estimated development cost |
| rice_score | FLOAT | YES | NULL | RICE score (Reach × Impact × Confidence / Effort) |
| user_requests_count | INTEGER | YES | 0 | Number of user requests for this feature |
| usage_gap_evidence | TEXT | YES | NULL | Evidence of usage gaps |
| competitor_has_feature | BOOLEAN | YES | FALSE | Whether competitors have this feature |
| competitor_analysis | TEXT | YES | NULL | Competitor analysis notes |
| success_metrics | JSON | YES | [] | KPIs to measure success |
| acceptance_criteria | JSON | YES | [] | Acceptance criteria |
| status | VARCHAR(50) | YES | 'proposed' | Status: proposed, approved, in_progress, implemented, rejected |
| rejection_reason | TEXT | YES | NULL | Reason for rejection |
| implemented_in_sprint | VARCHAR(100) | YES | NULL | Sprint where implemented |
| implementation_notes | TEXT | YES | NULL | Implementation notes |
| implemented_at | DATETIME | YES | NULL | When implemented |
| actual_roi | FLOAT | YES | NULL | Actual ROI after implementation |
| user_satisfaction | FLOAT | YES | NULL | User satisfaction rating 1–5 |
| adoption_rate | FLOAT | YES | NULL | Feature adoption rate (% of users) |
| recommended_by | VARCHAR(100) | NO | 'ai_analyzer' | Who/what generated the recommendation |
| recommended_at | DATETIME | YES | utc_now | When recommendation was generated |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `model_optimizations`

**Description:** ML model optimization recommendations and tracking.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| optimization_id | INTEGER | NO | autoincrement | Primary key |
| model_name | VARCHAR(100) | NO | — | Model name (e.g. price_predictor, sentiment_analyzer) |
| model_version | VARCHAR(50) | YES | NULL | Model version |
| optimization_type | VARCHAR(100) | NO | — | Type: hyperparameter, feature_engineering, architecture |
| current_config | JSON | NO | — | Current hyperparameters/features |
| current_metrics | JSON | YES | NULL | Current performance metrics |
| recommended_config | JSON | NO | — | Recommended configuration |
| expected_improvement | FLOAT | YES | NULL | Expected metric improvement (%) |
| confidence_level | FLOAT | YES | NULL | AI confidence in recommendation (0–1) |
| rationale | TEXT | NO | — | Rationale for the optimization |
| analysis_details | JSON | YES | {} | Detailed analysis data |
| status | VARCHAR(50) | YES | 'proposed' | Status: proposed, testing, applied, rejected, rolled_back |
| applied_at | DATETIME | YES | NULL | When optimization was applied |
| applied_by | VARCHAR(100) | YES | NULL | Who applied the optimization |
| actual_improvement | FLOAT | YES | NULL | Actual improvement after application |
| post_application_metrics | JSON | YES | NULL | Metrics after application |
| validation_notes | TEXT | YES | NULL | Validation notes |
| rolled_back_at | DATETIME | YES | NULL | When optimization was rolled back |
| rollback_reason | TEXT | YES | NULL | Reason for rollback |
| recommended_by | VARCHAR(100) | NO | 'ai_optimizer' | Who/what generated the recommendation |
| recommended_at | DATETIME | YES | utc_now | When recommendation was generated |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `ai_analysis_reports`

**Description:** Comprehensive analysis reports generated periodically with health scores and recommendations.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| report_id | INTEGER | NO | autoincrement | Primary key |
| report_date | DATETIME | NO | — | Report date |
| period | VARCHAR(50) | NO | — | Reporting period: daily, weekly, monthly |
| period_start | DATETIME | NO | — | Period start timestamp |
| period_end | DATETIME | NO | — | Period end timestamp |
| overall_health_score | FLOAT | NO | — | Overall health score (0–100) |
| operational_health | FLOAT | NO | — | Operational health score (0–100) |
| model_health | FLOAT | NO | — | Model health score (0–100) |
| code_health | FLOAT | NO | — | Code health score (0–100) |
| user_satisfaction_score | FLOAT | YES | NULL | User satisfaction score |
| executive_summary | TEXT | NO | — | Executive summary narrative |
| key_achievements | JSON | YES | [] | List of key achievements |
| critical_findings | JSON | YES | [] | List of critical findings |
| key_insights | JSON | YES | [] | List of key insights |
| incidents_detected | INTEGER | YES | 0 | Incidents detected in period |
| incidents_resolved | INTEGER | YES | 0 | Incidents resolved in period |
| critical_incidents | INTEGER | YES | 0 | Critical incidents count |
| code_issues_found | INTEGER | YES | 0 | Code issues found in period |
| code_issues_fixed | INTEGER | YES | 0 | Code issues fixed in period |
| features_recommended | INTEGER | YES | 0 | Features recommended |
| optimizations_suggested | INTEGER | YES | 0 | Optimizations suggested |
| model_accuracy_trend | FLOAT | YES | NULL | Model accuracy % change from prior period |
| win_rate_trend | FLOAT | YES | NULL | Win rate % change from prior period |
| api_error_rate_trend | FLOAT | YES | NULL | API error rate % change from prior period |
| top_recommendations | JSON | YES | [] | Prioritized action items |
| quick_wins | JSON | YES | [] | Easy improvements |
| strategic_initiatives | JSON | YES | [] | Long-term improvements |
| recommendations_implemented | INTEGER | YES | 0 | Recommendations implemented |
| implementation_impact_summary | TEXT | YES | NULL | Summary of implementation impact |
| total_roi_generated | FLOAT | YES | NULL | Total ROI from implemented recommendations |
| generation_time_seconds | FLOAT | YES | NULL | Report generation time in seconds |
| tokens_used | INTEGER | YES | NULL | LLM tokens used for report |
| llm_model_used | VARCHAR(100) | YES | NULL | LLM model used for generation |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |

---

### Table: `recommendation_impact`

**Description:** Tracks the impact of implemented recommendations to improve future suggestions.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| impact_id | INTEGER | NO | autoincrement | Primary key |
| recommendation_type | ENUM(RecommendationType) | NO | — | Type: code_refactor, model_tuning, feature_development, bug_fix, etc. |
| recommendation_id | INTEGER | YES | NULL | Reference to specific recommendation table |
| recommendation_title | VARCHAR(255) | NO | — | Recommendation title |
| implementation_date | DATETIME | NO | — | When recommendation was implemented |
| implemented_by | VARCHAR(100) | YES | NULL | Who implemented the recommendation |
| metric_name | VARCHAR(100) | NO | — | Name of the measured metric |
| baseline_value | FLOAT | NO | — | Metric value before implementation |
| baseline_date | DATETIME | NO | — | Date of baseline measurement |
| post_value | FLOAT | YES | NULL | Metric value after implementation |
| post_date | DATETIME | YES | NULL | Date of post measurement |
| absolute_change | FLOAT | YES | NULL | Absolute metric change |
| percentage_change | FLOAT | YES | NULL | Percentage metric change |
| impact_assessment | VARCHAR(50) | YES | NULL | Assessment: positive, neutral, negative |
| estimated_cost | FLOAT | YES | NULL | Estimated development cost |
| estimated_value | FLOAT | YES | NULL | Estimated value generated |
| actual_roi | FLOAT | YES | NULL | Actual return on investment |
| success_factors | JSON | YES | [] | What made this successful |
| failure_factors | JSON | YES | [] | What could be improved |
| lessons_learned | TEXT | YES | NULL | Lessons learned narrative |
| notes | TEXT | YES | NULL | Additional notes |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `analysis_tasks`

**Description:** Scheduled and running analysis tasks with progress tracking.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| task_id | INTEGER | NO | autoincrement | Primary key |
| task_type | VARCHAR(100) | NO | — | Type: full_analysis, incident_scan, code_review, etc. |
| description | VARCHAR(500) | YES | NULL | Task description |
| status | ENUM(AnalysisStatus) | YES | PENDING | Status: pending, running, completed, failed |
| progress | FLOAT | YES | 0.0 | Progress percentage (0–100) |
| current_step | VARCHAR(255) | YES | NULL | Current step description |
| scheduled_at | DATETIME | YES | utc_now | When task was scheduled |
| started_at | DATETIME | YES | NULL | When task started executing |
| completed_at | DATETIME | YES | NULL | When task completed |
| results_summary | JSON | YES | {} | Results summary |
| error_message | TEXT | YES | NULL | Error message if task failed |
| tokens_used | INTEGER | YES | 0 | LLM tokens consumed |
| api_calls_made | INTEGER | YES | 0 | API calls made |
| triggered_by | VARCHAR(100) | YES | NULL | Trigger source: scheduler, admin, webhook |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `app_notifications`

**Description:** In-app popup notifications for admin users with real-time display support.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| notification_id | INTEGER | NO | autoincrement | Primary key |
| title | VARCHAR(255) | NO | — | Notification title |
| message | TEXT | NO | — | Notification message body |
| notification_type | VARCHAR(50) | NO | — | Type: incident_critical, weekly_summary, etc. |
| priority | VARCHAR(20) | YES | 'medium' | Priority: low, medium, high, critical |
| user_id | INTEGER | YES | NULL | Target user ID (NULL = all admins) |
| link | VARCHAR(500) | YES | NULL | Link to relevant page |
| action_text | VARCHAR(100) | YES | NULL | Action button text |
| action_url | VARCHAR(500) | YES | NULL | Action button URL |
| is_read | BOOLEAN | YES | FALSE | Whether notification has been read |
| read_at | DATETIME | YES | NULL | When notification was read |
| is_dismissed | BOOLEAN | YES | FALSE | Whether notification has been dismissed |
| dismissed_at | DATETIME | YES | NULL | When notification was dismissed |
| extra_data | JSON | YES | {} | Additional metadata |
| incident_id | INTEGER | YES | NULL | Related incident ID |
| report_id | INTEGER | YES | NULL | Related report ID |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| expires_at | DATETIME | YES | NULL | Auto-dismiss expiry timestamp |

---

### Table: `scheduler_settings`

**Description:** Persisted scheduler settings across application restarts.
**Source Model:** `src/database/ops_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| setting_id | INTEGER | NO | autoincrement | Primary key |
| setting_key | VARCHAR(100) | NO | — | Setting key (unique) |
| setting_value | JSON | YES | NULL | Setting value as JSON |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |
| updated_by | VARCHAR(100) | YES | NULL | Who last updated the setting |

---

## Strategy System (Extended)

### Table: `investment_strategies` (full columns)

**Description:** Core investment strategy model with comprehensive definitions, rules, parameters, and performance metadata.
**Source Model:** `src/database/strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| name | VARCHAR(200) | NO | — | Strategy name (unique, indexed) |
| slug | VARCHAR(200) | NO | — | URL-friendly slug (unique, indexed) |
| description | TEXT | YES | NULL | Short description |
| detailed_description | TEXT | YES | NULL | Detailed description |
| category | ENUM(StrategyCategory) | NO | — | Category: value, growth, momentum, income, quality, etc. |
| sub_category | VARCHAR(100) | YES | NULL | Sub-category |
| risk_level | ENUM(RiskLevel) | NO | — | Risk level: very_low, low, moderate, high, very_high |
| time_horizon | ENUM(TimeHorizon) | NO | — | Time horizon: intraday, short_term, medium_term, long_term, multi_year |
| best_market_condition | ENUM(MarketCondition) | YES | ALL_CONDITIONS | Best market condition for this strategy |
| worst_market_condition | ENUM(MarketCondition) | YES | NULL | Worst market condition for this strategy |
| entry_rules | JSON | YES | NULL | Position entry conditions |
| exit_rules | JSON | YES | NULL | Position exit conditions |
| position_sizing_rules | JSON | YES | NULL | Position sizing rules |
| rebalancing_rules | JSON | YES | NULL | Rebalancing rules |
| screening_criteria | JSON | YES | NULL | Stock selection criteria |
| universe | VARCHAR(50) | YES | 'sp500' | Stock universe |
| sector_focus | JSON | YES | NULL | Focused sectors |
| sector_exclusions | JSON | YES | NULL | Excluded sectors |
| expected_annual_return | FLOAT | YES | NULL | Expected annual return |
| expected_volatility | FLOAT | YES | NULL | Expected volatility |
| expected_sharpe_ratio | FLOAT | YES | NULL | Expected Sharpe ratio |
| expected_sortino_ratio | FLOAT | YES | NULL | Expected Sortino ratio |
| expected_max_drawdown | FLOAT | YES | NULL | Expected maximum drawdown |
| win_rate | FLOAT | YES | NULL | Percentage of winning trades |
| profit_factor | FLOAT | YES | NULL | Gross profit / gross loss |
| backtest_start_date | DATETIME | YES | NULL | Backtest start date |
| backtest_end_date | DATETIME | YES | NULL | Backtest end date |
| backtest_cagr | FLOAT | YES | NULL | Backtest compound annual growth rate |
| backtest_sharpe | FLOAT | YES | NULL | Backtest Sharpe ratio |
| backtest_max_drawdown | FLOAT | YES | NULL | Backtest maximum drawdown |
| backtest_total_trades | INTEGER | YES | NULL | Total trades in backtest |
| typical_turnover | FLOAT | YES | NULL | Annual turnover rate |
| estimated_transaction_costs | FLOAT | YES | NULL | Estimated transaction costs (%) |
| minimum_capital | FLOAT | YES | 10000 | Minimum capital required |
| maximum_positions | INTEGER | YES | 20 | Maximum positions |
| minimum_positions | INTEGER | YES | 5 | Minimum positions |
| data_requirements | JSON | YES | NULL | Required data feeds |
| computation_complexity | VARCHAR(20) | YES | NULL | Complexity: low, medium, high |
| rebalancing_frequency | VARCHAR(50) | YES | NULL | Frequency: daily, weekly, monthly, quarterly |
| suitable_for_beginners | BOOLEAN | YES | FALSE | Whether suitable for beginners |
| requires_active_management | BOOLEAN | YES | FALSE | Whether active management is required |
| tax_efficient | BOOLEAN | YES | TRUE | Whether strategy is tax-efficient |
| dynamic_expected_return | FLOAT | YES | NULL | Dynamically calculated expected return |
| last_return_calculated_at | DATETIME | YES | NULL | When dynamic return was last calculated |
| author | VARCHAR(100) | YES | NULL | Strategy author |
| source | VARCHAR(200) | YES | NULL | Source (academic paper, practitioner, etc.) |
| version | VARCHAR(20) | YES | '1.0' | Strategy version |
| is_active | BOOLEAN | YES | TRUE | Whether strategy is active |
| is_verified | BOOLEAN | YES | FALSE | Whether strategy is verified |
| origin_paragraph | TEXT | YES | NULL | Intellectual heritage and key figures behind the strategy approach (seeded by category) |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `asset_classes`

**Description:** Asset class definitions with characteristics for strategy allocation.
**Source Model:** `src/database/strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| name | VARCHAR(100) | NO | — | Asset class name (unique) |
| code | VARCHAR(20) | NO | — | Short code (unique) |
| description | TEXT | YES | NULL | Asset class description |
| parent_class | VARCHAR(50) | YES | NULL | Parent class for hierarchy |
| typical_return | FLOAT | YES | NULL | Typical historical return |
| typical_volatility | FLOAT | YES | NULL | Typical historical volatility |
| liquidity_level | VARCHAR(20) | YES | NULL | Liquidity: high, medium, low |
| is_active | BOOLEAN | YES | TRUE | Whether asset class is active |

---

### Table: `strategy_performance`

**Description:** Actual strategy performance records over time periods.
**Source Model:** `src/database/strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| strategy_id | INTEGER | NO | — | FK → investment_strategies.id |
| period_start | DATETIME | NO | — | Period start timestamp |
| period_end | DATETIME | NO | — | Period end timestamp |
| period_type | VARCHAR(20) | YES | NULL | Period type: daily, weekly, monthly, quarterly, yearly |
| return_pct | FLOAT | YES | NULL | Return percentage |
| benchmark_return_pct | FLOAT | YES | NULL | Benchmark return percentage |
| alpha | FLOAT | YES | NULL | Alpha (excess return) |
| beta | FLOAT | YES | NULL | Beta (market sensitivity) |
| sharpe_ratio | FLOAT | YES | NULL | Sharpe ratio |
| sortino_ratio | FLOAT | YES | NULL | Sortino ratio |
| max_drawdown | FLOAT | YES | NULL | Maximum drawdown |
| volatility | FLOAT | YES | NULL | Return volatility |
| num_trades | INTEGER | YES | NULL | Number of trades |
| win_rate | FLOAT | YES | NULL | Win rate percentage |
| avg_win | FLOAT | YES | NULL | Average win amount |
| avg_loss | FLOAT | YES | NULL | Average loss amount |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |

---

### Table: `user_strategy_preferences`

**Description:** User preferences for strategy matching and portfolio construction.
**Source Model:** `src/database/strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| user_id | INTEGER | NO | — | FK → users.id |
| risk_tolerance | INTEGER | YES | NULL | Risk tolerance 1–10 |
| investment_horizon | ENUM(TimeHorizon) | YES | NULL | Preferred investment horizon |
| investment_goal | VARCHAR(100) | YES | NULL | Goal: growth, income, preservation, etc. |
| preferred_categories | JSON | YES | NULL | Preferred strategy categories |
| excluded_categories | JSON | YES | NULL | Excluded strategy categories |
| preferred_sectors | JSON | YES | NULL | Preferred sectors |
| excluded_sectors | JSON | YES | NULL | Excluded sectors |
| min_diversification | INTEGER | YES | NULL | Minimum number of holdings |
| max_single_position | FLOAT | YES | NULL | Maximum single position size |
| tax_sensitivity | VARCHAR(20) | YES | NULL | Tax sensitivity: low, medium, high |
| esg_preference | BOOLEAN | YES | FALSE | Whether ESG is preferred |
| available_capital | FLOAT | YES | NULL | Available capital for investing |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `strategy_signals`

**Description:** Real-time strategy signals for buy/sell/hold recommendations.
**Source Model:** `src/database/strategy_models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| strategy_id | INTEGER | NO | — | FK → investment_strategies.id |
| signal_date | DATETIME | NO | — | Date of the signal |
| ticker | VARCHAR(10) | NO | — | Stock ticker |
| signal_type | VARCHAR(20) | YES | NULL | Signal type: buy, sell, hold, close |
| signal_strength | FLOAT | YES | NULL | Signal strength (−1 to 1) |
| suggested_entry_price | FLOAT | YES | NULL | Suggested entry price |
| suggested_stop_loss | FLOAT | YES | NULL | Suggested stop loss |
| suggested_take_profit | FLOAT | YES | NULL | Suggested take profit |
| position_size_pct | FLOAT | YES | NULL | Suggested position size (%) |
| signal_reasons | JSON | YES | NULL | List of reasons for the signal |
| confidence | FLOAT | YES | NULL | Confidence score (0–100) |
| is_active | BOOLEAN | YES | TRUE | Whether signal is still active |
| expiry_date | DATETIME | YES | NULL | Signal expiry date |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |

---

## Core Models (Missing)

### Table: `orders`

**Description:** Trading order model tracking both paper and live orders with broker integration.
**Source Model:** `src/database/models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| user_id | INTEGER | NO | — | FK → users.id (CASCADE delete) |
| symbol | VARCHAR(10) | NO | — | Stock ticker symbol |
| side | ENUM(OrderSide) | NO | — | Order side: buy, sell |
| order_type | ENUM(OrderType) | NO | — | Type: market, limit, stop, stop_limit |
| quantity | NUMERIC(18,8) | NO | — | Order quantity (supports fractional shares) |
| limit_price | NUMERIC(12,2) | YES | NULL | Limit price in USD |
| stop_price | NUMERIC(12,2) | YES | NULL | Stop price in USD |
| time_in_force | VARCHAR(10) | YES | 'day' | Time in force: day, gtc, ioc, fok |
| status | ENUM(OrderStatus) | YES | pending | Status: pending, filled, partially_filled, cancelled, rejected, expired |
| filled_quantity | NUMERIC(18,8) | YES | 0 | Filled quantity (fractional shares) |
| filled_price | NUMERIC(12,2) | YES | NULL | Average fill price in USD |
| is_paper | BOOLEAN | YES | TRUE | Whether this is a paper trade |
| extended_hours | BOOLEAN | YES | FALSE | Whether extended hours trading |
| broker_order_id | VARCHAR(100) | YES | NULL | External broker order ID |
| client_order_id | VARCHAR(50) | YES | NULL | Client-generated order ID |
| is_deleted | BOOLEAN | YES | FALSE | Soft delete flag (DB-009) |
| deleted_at | DATETIME | YES | NULL | Soft delete timestamp |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |
| executed_at | DATETIME | YES | NULL | When order was executed |

---

### Table: `ai_explanations`

**Description:** Cached AI-generated explanations for financial concepts (DB-004).
**Source Model:** `src/database/models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| concept_key | VARCHAR(20) | NO | — | Unique concept identifier (indexed) |
| concept_name | VARCHAR(200) | NO | — | Human-readable concept name |
| explanation | TEXT | NO | — | Full AI-generated explanation |
| explanation_simple | TEXT | YES | NULL | Simplified explanation |
| category | VARCHAR(50) | YES | 'general' | Concept category |
| query_count | INTEGER | YES | 1 | Number of times concept was queried |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

### Table: `system_config`

**Description:** System configuration key-value storage.
**Source Model:** `src/database/models.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| key | VARCHAR(100) | NO | — | Configuration key (unique) |
| value | TEXT | YES | NULL | Configuration value |
| description | TEXT | YES | NULL | Setting description |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |

---

## Fundamental Cache

### Table: `fundamental_analysis_cache`

**Description:** Cached fundamental analysis results for stocks, updated only when new quarterly/annual statements are released.
**Source Model:** `src/services/fundamental_cache.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| ticker | VARCHAR(10) | NO | — | Stock ticker (unique, indexed) |
| company_name | VARCHAR(200) | YES | NULL | Company name |
| sector | VARCHAR(100) | YES | NULL | Company sector |
| industry | VARCHAR(100) | YES | NULL | Company industry |
| current_price | FLOAT | YES | NULL | Current stock price (updated more frequently) |
| price_updated_at | DATETIME | YES | NULL | When price was last updated |
| intrinsic_value | FLOAT | YES | NULL | Composite intrinsic value |
| dcf_value | FLOAT | YES | NULL | DCF model value |
| fmp_dcf_value | FLOAT | YES | NULL | FMP DCF value |
| ddm_value | FLOAT | YES | NULL | Dividend discount model value |
| comparable_value | FLOAT | YES | NULL | Comparable companies value |
| residual_income_value | FLOAT | YES | NULL | Residual income model value |
| company_rating | VARCHAR(10) | YES | NULL | Company rating (A++, A+, A, B+, etc.) |
| rating_recommendation | VARCHAR(50) | YES | NULL | Rating recommendation |
| analyst_target | FLOAT | YES | NULL | Analyst target price |
| analyst_count | INTEGER | YES | NULL | Number of covering analysts |
| pe_ratio | FLOAT | YES | NULL | Price-to-earnings ratio |
| pb_ratio | FLOAT | YES | NULL | Price-to-book ratio |
| ps_ratio | FLOAT | YES | NULL | Price-to-sales ratio |
| peg_ratio | FLOAT | YES | NULL | Price/earnings-to-growth ratio |
| ev_ebitda | FLOAT | YES | NULL | Enterprise value / EBITDA |
| roe | FLOAT | YES | NULL | Return on equity |
| roa | FLOAT | YES | NULL | Return on assets |
| roic | FLOAT | YES | NULL | Return on invested capital |
| gross_margin | FLOAT | YES | NULL | Gross profit margin |
| operating_margin | FLOAT | YES | NULL | Operating profit margin |
| net_margin | FLOAT | YES | NULL | Net profit margin |
| current_ratio | FLOAT | YES | NULL | Current ratio |
| quick_ratio | FLOAT | YES | NULL | Quick ratio |
| debt_to_equity | FLOAT | YES | NULL | Debt-to-equity ratio |
| dividend_yield | FLOAT | YES | NULL | Dividend yield |
| payout_ratio | FLOAT | YES | NULL | Dividend payout ratio |
| ratios_json | JSON | YES | NULL | Full financial ratios as JSON |
| confidence | FLOAT | YES | NULL | Analysis confidence score |
| verdict | VARCHAR(50) | YES | NULL | Analysis verdict |
| undervalued | BOOLEAN | YES | NULL | Whether stock is undervalued |
| upside_potential | FLOAT | YES | NULL | Upside potential percentage |
| last_fiscal_year | INTEGER | YES | NULL | Last fiscal year (e.g. 2024) |
| last_fiscal_quarter | VARCHAR(10) | YES | NULL | Last fiscal quarter (Q1–Q4) |
| last_fiscal_period_end | DATETIME | YES | NULL | End date of last financial statement |
| last_statement_filing_date | DATETIME | YES | NULL | When last statement was filed |
| analysis_data_json | JSON | YES | NULL | Full FundamentalAnalysis as JSON |
| errors_json | JSON | YES | NULL | Errors encountered during analysis |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |
| last_full_analysis_at | DATETIME | YES | NULL | When full analysis was last run |
| next_check_at | DATETIME | YES | NULL | When to next check for new statements |
| is_stale | BOOLEAN | YES | FALSE | Whether cache is stale |
| needs_refresh | BOOLEAN | YES | FALSE | Whether cache needs refresh |

---

### Table: `earnings_calendar_cache`

**Description:** Cache of upcoming and recent earnings announcements, used to trigger fundamental analysis refreshes.
**Source Model:** `src/services/fundamental_cache.py`

| Column | Data Type | Nullable | Default | Description |
|--------|-----------|----------|---------|-------------|
| id | INTEGER | NO | autoincrement | Primary key |
| ticker | VARCHAR(10) | NO | — | Stock ticker (indexed) |
| earnings_date | DATETIME | NO | — | Earnings announcement date (indexed) |
| fiscal_year | INTEGER | YES | NULL | Fiscal year |
| fiscal_quarter | VARCHAR(10) | YES | NULL | Fiscal quarter (Q1–Q4) |
| eps_estimated | FLOAT | YES | NULL | Estimated earnings per share |
| eps_actual | FLOAT | YES | NULL | Actual earnings per share |
| revenue_estimated | FLOAT | YES | NULL | Estimated revenue |
| revenue_actual | FLOAT | YES | NULL | Actual revenue |
| is_confirmed | BOOLEAN | YES | FALSE | Whether earnings date is confirmed |
| has_reported | BOOLEAN | YES | FALSE | Whether company has reported |
| created_at | DATETIME | YES | utc_now | Record creation timestamp |
| updated_at | DATETIME | YES | utc_now | Last update timestamp (auto-updated) |


---

## Updated Data Lineage (v5.6.0)

### Complete Source → Storage → UI Data Flow

```
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                    DATA LINEAGE: SOURCE → STORAGE → UI (v5.6.0)                     │
├─────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                     │
│  FMP API ─────────────┬──→ stock_valuations (dcf_value, current_price, ratios)      │
│  (300 req/min)        ├──→ fundamental_analysis_cache (fmp_dcf_value, fmp_rating)    │
│                       ├──→ stock_strategy_alignments (current_price, pe_ratio)       │
│                       ├──→ support_resistance_cache (via analytics_service)          │
│                       ├──→ news_signal_cache (news articles for heuristic)           │
│                       └──→ stock_data (cached quotes, market cap)                   │
│                                                                                     │
│  yfinance ────────────┬──→ stock_valuations (fallback when FMP fails)               │
│  (fallback)           └──→ fundamental_analysis_cache (fallback path)               │
│                                                                                     │
│  Claude API ──────────┬──→ ai_explanations (AI Professor cache)                     │
│  (primary LLM)        ├──→ llm_response_cache (unified LLM response cache)         │
│                       ├──→ analysis_results (AI Committee debate results)            │
│                       └──→ news_signal_cache (AI signal reasoning)                  │
│                                                                                     │
│  Grok API ────────────┬──→ ai_explanations (AI Professor fallback)                  │
│  (fallback LLM)       ├──→ llm_response_cache (fallback responses)                 │
│                       └──→ news_signal_cache (fallback reasoning)                   │
│                                                                                     │
│  SnapTrade API ───────┬──→ broker_connections (provider credentials)                │
│                       └──→ [External: brokerage accounts, positions, orders]        │
│                                                                                     │
│  Polygon API ─────────┬──→ data_providers (health status, circuit breaker)           │
│  (secondary data)     └──→ provider_field_mappings (17 field mappings)              │
│                                                                                     │
│  Tiingo API ──────────┬──→ data_providers (health status, circuit breaker)           │
│  (tertiary data)      └──→ provider_field_mappings (13 field mappings)              │
│                                                                                     │
│  DuckDuckGo ──────────┬──→ stock_valuations (recent_headlines for sentiment)        │
│                       └──→ news_signal_cache (article_count, key_factors)           │
│                                                                                     │
│  Stripe API ──────────┬──→ subscription_tiers (tier definitions)                    │
│                       ├──→ subscriptions (user subscription status)                 │
│                       ├──→ compute_credits (balance tracking)                       │
│                       ├──→ credit_transactions (debit/credit ledger)                │
│                       ├──→ payments (payment records)                               │
│                       └──→ billing_metrics (aggregated billing stats)               │
│                                                                                     │
│  User Input ──────────┬──→ users (registration, profile)                            │
│                       ├──→ user_portfolios (portfolio creation)                     │
│                       ├──→ investments (stock holdings)                              │
│                       ├──→ custom_strategies (user-built strategies)                │
│                       ├──→ strategy_kpi_selections (KPI criteria)                   │
│                       ├──→ chart_states (saved chart configurations)                │
│                       ├──→ news_alerts (alert subscriptions)                        │
│                       └──→ orders (trade orders)                                    │
│                                                                                     │
│  System Events ───────┬──→ audit_logs (all security events)                         │
│                       ├──→ login_attempts (auth attempts)                           │
│                       ├──→ user_sessions (active sessions)                          │
│                       ├──→ operation_incidents (ops alerts)                         │
│                       ├──→ performance_metrics (system health)                      │
│                       └──→ llm_provider_health_logs (LLM provider status)          │
│                                                                                     │
│  Batch Jobs ──────────┬──→ stock_strategy_alignments (weekly refresh)               │
│                       ├──→ fundamental_analysis_cache (earnings-driven refresh)     │
│                       ├──→ earnings_calendar_cache (FMP earnings calendar)          │
│                       └──→ data_providers (health status updates)                   │
│                                                                                     │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### API Route → Database Model Mappings (Complete)

| API Route Module | Primary DB Models | Operations |
|------------------|-------------------|------------|
| `auth.py` | User, UserSession, LoginAttempt, AuditLog | Auth, sessions, 2FA |
| `analysis.py` | StockValuation, AnalysisResult, AIExplanation | Deep analysis, AI Committee |
| `analytics_advanced.py` | ChartState, SupportResistanceCache | OHLCV, indicators, S/R |
| `broker.py` | BrokerConnection, PaperTradingAccount/Position/Order | Connect, trade |
| `news.py` | NewsSignalCache, NewsAlert | AI signals, alerts |
| `market.py` | StockData | Quotes, historical, sectors |
| `portfolios.py` | UserPortfolio, Investment | CRUD, positions |
| `strategies.py` | InvestmentStrategy, StockStrategyAlignment | Recommend, align |
| `custom_strategies.py` | CustomStrategy, KPIDefinition, StrategyKPISelection | User strategies |
| `trading.py` | Order, BrokerConnection | Orders, execution |
| `billing.py` | SubscriptionTier, Subscription, ComputeCredit, CreditTransaction | Billing |
| `admin.py` | User, SystemSetting, PlatformConfig, AuditLog | Admin panel |
| `options.py` | (computed, no DB) | Black-Scholes pricing |
| `crypto.py` | (external APIs) | Crypto market data |
| `tax.py` | UserPortfolio, Investment | Tax-loss harvesting |
| `reports.py` | AnalysisResult, UserPortfolio | PDF/Excel/CSV/JSON export |
| `health.py` | (computed) | Health probes, readiness |
| `webhooks.py` | Subscription, CreditTransaction | Stripe webhook processing |


## Signal Distribution

### Table: `signal_distribution_lists`

**Description:** Owner-managed lists of recipients for WhatsApp signal delivery. Each list belongs to a single user and can be activated/deactivated independently.
**Source Model:** `src/database/signal_distribution_models.py`
**Migration:** `024_signal_distribution_tables`

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | UUID | NO | uuid4 | Primary key (safe for URL exposure) | PRIMARY KEY |
| `owner_user_id` | INTEGER | NO | — | Owning user | FK → users.id (CASCADE), INDEX |
| `name` | VARCHAR(100) | NO | — | List name | — |
| `description` | TEXT | YES | NULL | List description | — |
| `is_active` | BOOLEAN | NO | TRUE | Whether list is active | — |
| `created_at` | DATETIME(tz) | NO | utc_now | Record creation timestamp | — |
| `updated_at` | DATETIME(tz) | NO | utc_now | Last update timestamp | ON UPDATE |

**Relationships:**
- One-to-Many → `signal_distribution_members`
- One-to-Many → `signal_sends`

---

### Table: `signal_distribution_members`

**Description:** Individual WhatsApp/email recipients belonging to a distribution list. WhatsApp numbers stored in E.164 format.
**Source Model:** `src/database/signal_distribution_models.py`
**Migration:** `024_signal_distribution_tables`

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | UUID | NO | uuid4 | Primary key | PRIMARY KEY |
| `list_id` | UUID | NO | — | Parent distribution list | FK → signal_distribution_lists.id (CASCADE), INDEX |
| `name` | VARCHAR(100) | NO | — | Recipient name | — |
| `whatsapp_number` | VARCHAR(20) | NO | — | E.164 format (e.g. +14155552671) | — |
| `email` | VARCHAR(255) | YES | NULL | Optional email address | — |
| `is_active` | BOOLEAN | NO | TRUE | Whether member is active | — |
| `snaptrade_connected` | BOOLEAN | NO | FALSE | True when member has linked brokerage via SnapTrade | — |
| `created_at` | DATETIME(tz) | NO | utc_now | Record creation timestamp | — |

**Relationships:**
- Many-to-One → `signal_distribution_lists`
- One-to-Many → `signal_sends`

---

### Table: `signal_sends`

**Description:** Audit record for every signal delivery attempt. One row per (signal, member, channel) combination. Tracks delivery status, replies, and trade execution.
**Source Model:** `src/database/signal_distribution_models.py`
**Migration:** `024_signal_distribution_tables`

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | UUID | NO | uuid4 | Primary key | PRIMARY KEY |
| `signal_id` | INTEGER | NO | — | Source community signal | FK → community_signals.id (CASCADE), INDEX |
| `list_id` | UUID | YES | NULL | Distribution list used | FK → signal_distribution_lists.id (SET NULL) |
| `member_id` | UUID | YES | NULL | Recipient member | FK → signal_distribution_members.id (SET NULL) |
| `channel` | VARCHAR(20) | NO | — | Delivery channel: whatsapp, email, in_app | — |
| `sent_at` | DATETIME(tz) | NO | utc_now | When message was sent | — |
| `delivered` | BOOLEAN | YES | NULL | NULL=unknown, True=confirmed delivery | — |
| `reply_received` | TEXT | YES | NULL | Raw reply text from recipient | — |
| `order_placed` | BOOLEAN | NO | FALSE | Whether trade was executed via reply | — |
| `order_id` | VARCHAR(100) | YES | NULL | SnapTrade order ID if placed | — |

**Relationships:**
- Many-to-One → `signal_distribution_lists`
- Many-to-One → `signal_distribution_members`

---

## User Alerts

### Table: `user_alerts`

**Description:** User-defined price/news alerts per ticker with configurable delivery channels and expiration.
**Source Migration:** `022_user_alerts` (3 PostgreSQL ENUMs: `alerttype`, `alertstatus`, `alertdelivery`)

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key | PRIMARY KEY |
| `user_id` | INTEGER | NO | — | Alert owner | FK → users.id (CASCADE), INDEX |
| `ticker` | VARCHAR(20) | NO | — | Stock ticker symbol | INDEX |
| `alert_type` | ENUM(alerttype) | NO | — | price_above, price_below, pct_change, news_keyword, volume_spike | — |
| `threshold` | NUMERIC(18,6) | YES | NULL | Trigger threshold value | — |
| `keyword` | VARCHAR(255) | YES | NULL | Keyword for news_keyword alerts | — |
| `delivery` | ENUM(alertdelivery) | NO | 'in_app' | Delivery channel: in_app, email, both | — |
| `status` | ENUM(alertstatus) | NO | 'active' | Alert status: active, triggered, paused, expired | INDEX |
| `note` | TEXT | YES | NULL | User note | — |
| `expires_at` | DATETIME(tz) | YES | NULL | Alert expiration timestamp | — |
| `triggered_at` | DATETIME(tz) | YES | NULL | When alert was triggered | — |
| `triggered_value` | NUMERIC(18,6) | YES | NULL | Value that triggered the alert | — |
| `created_at` | DATETIME(tz) | NO | now() | Record creation timestamp | — |
| `updated_at` | DATETIME(tz) | NO | now() | Last update timestamp | — |

**Indexes:**
- `ix_user_alerts_user_id` on `user_id`
- `ix_user_alerts_ticker` on `ticker`
- `ix_user_alerts_status` on `status`
- `ix_user_alerts_user_status` on `(user_id, status)`
- `ix_user_alerts_ticker_status` on `(ticker, status)`

---

### Table: `alert_trigger_logs`

**Description:** Immutable fire-event log for triggered user alerts. Records the trigger value and delivery status.
**Source Migration:** `022_user_alerts`

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key | PRIMARY KEY |
| `alert_id` | INTEGER | NO | — | Parent alert | FK → user_alerts.id (CASCADE), INDEX |
| `user_id` | INTEGER | NO | — | Alert owner | FK → users.id (CASCADE), INDEX |
| `ticker` | VARCHAR(20) | NO | — | Stock ticker symbol | — |
| `trigger_value` | NUMERIC(18,6) | YES | NULL | Value that triggered the alert | — |
| `metadata` | JSONB | YES | NULL | Additional trigger metadata | — |
| `delivered` | BOOLEAN | NO | FALSE | Whether notification was delivered | — |
| `created_at` | DATETIME(tz) | NO | now() | When the alert was triggered | INDEX |

**Indexes:**
- `ix_alert_trigger_logs_alert_id` on `alert_id`
- `ix_alert_trigger_logs_user_id` on `user_id`
- `ix_alert_trigger_logs_created_at` on `created_at`

---

## API Cost Tracking

### Table: `api_cost_tracking`

**Description:** Per-call cost records for all external API providers (data + AI + SDLC). Used by Admin Cost Dashboard to display spending by provider and trigger daily spend alerts.
**Source Model:** `src/database/cost_models.py`
**Migration:** `025_api_cost_tracking`

| Column | Data Type | Nullable | Default | Description | Constraints |
|--------|-----------|----------|---------|-------------|-------------|
| `id` | INTEGER | NO | autoincrement | Primary key | PRIMARY KEY |
| `provider` | VARCHAR(50) | NO | — | Provider name: fmp, polygon, tiingo, yfinance, gemini, claude, grok, sdlc | INDEX |
| `call_type` | VARCHAR(100) | NO | — | Endpoint path or model name | — |
| `tokens_in` | INTEGER | YES | NULL | Input/prompt tokens consumed (AI providers only) | — |
| `tokens_out` | INTEGER | YES | NULL | Output/completion tokens consumed (AI providers only) | — |
| `calls` | INTEGER | NO | 1 | Number of API calls in this record | — |
| `estimated_cost_usd` | NUMERIC(10,6) | YES | NULL | Estimated USD cost based on published pricing | — |
| `recorded_at` | DATETIME(tz) | NO | utc_now | When the call was recorded | INDEX |

**Indexes:**
- `ix_api_cost_tracking_provider` on `provider`
- `ix_api_cost_tracking_recorded_at` on `recorded_at`
- `ix_api_cost_tracking_provider_recorded` on `(provider, recorded_at)` — composite for dashboard queries

---

## Notes

1. All timestamps stored in UTC
2. JSON fields use PostgreSQL JSONB for indexing
3. Passwords hashed with Argon2id (memory=65536, time=3, parallelism=4)
4. TOTP secrets encrypted at rest with Fernet symmetric encryption
5. Session tokens are UUID v4
6. Audit logs retained for 7 years (compliance)
7. Stock data cache TTL: 5-15 minutes depending on field
8. Phase 3 tables created by Alembic migration `008_phase3` (2026-02-18)
9. Paper trading balances use NUMERIC(14,2) for financial precision
10. News signal cache expires after configurable TTL (default 1 hour)
11. Support/resistance cache expires based on period (shorter periods = shorter TTL)
12. Database pool: size=10, max_overflow=20 (tuned in production audit)
13. Total tables: 68 across 12 model files
14. Connection pooling via SQLAlchemy with NullPool for tests
15. Redis shared pool for caching, rate limiting, and response cache (v5.3 audit)
