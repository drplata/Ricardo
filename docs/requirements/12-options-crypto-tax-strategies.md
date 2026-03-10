<!-- Part of Requirements Specification v5.3.0 -->
<!-- See [Index](README.md) for full table of contents -->

## 18. Options Pricing & Strategies (v5.3)

### 18.1 Overview

Full options analysis suite with Black-Scholes pricing, Greeks computation, and multi-leg strategy building.

### 18.2 Features

- **Options Pricing Calculator**: Black-Scholes model for call/put theoretical pricing
- **Greeks Display**: Delta, Gamma, Theta, Vega, Rho — with plain-language explanations
- **Strategy Builder**: 8 pre-built strategy templates (Long Call, Long Put, Covered Call, Protective Put, Bull Call Spread, Bear Put Spread, Iron Condor, Straddle)
- **Strategy Analysis**: Max profit/loss, breakeven points, cost, risk/reward ratio
- **Educational Content**: Greeks explanation endpoint, strategy reference table

### 18.3 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| POST | `/api/v1/options/price` | Black-Scholes pricing | 1 |
| POST | `/api/v1/options/implied-volatility` | IV calculation | 1 |
| POST | `/api/v1/options/strategy/build` | Build a strategy | 1 |
| POST | `/api/v1/options/strategy/analyze` | Analyze P&L | 1 |
| GET | `/api/v1/options/strategy/recommendations` | Recommended strategies | 0 |
| GET | `/api/v1/options/greeks/explain` | Educational content | 0 |
| GET | `/api/v1/options/strategies/list` | Available strategies | 0 |

### 18.4 Frontend

**Route:** `/options`  
**Component:** Two-column layout — Pricing Calculator + Strategy Builder  
**Auth:** Required  

---

## 19. Cryptocurrency Support (v5.3)

### 19.1 Overview

Cryptocurrency market overview, asset browsing, portfolio metrics, and on-chain data.

### 19.2 Features

- **Market Overview**: Total market cap, 24h volume, BTC/ETH dominance, top gainers/losers
- **Asset Browser**: Top 20 crypto assets with search and category filter
- **Categories**: DeFi, Layer 1, Layer 2, Meme, Stablecoin, etc.
- **On-Chain Metrics**: Network data per symbol
- **Portfolio Metrics**: Crypto portfolio valuation
- **Recommendations**: AI-powered crypto recommendations
- **Education**: Crypto educational content

### 19.3 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| GET | `/api/v1/crypto/asset/{symbol}` | Asset detail | 0 |
| GET | `/api/v1/crypto/assets` | List assets | 0 |
| GET | `/api/v1/crypto/top` | Top assets | 0 |
| GET | `/api/v1/crypto/market-overview` | Market overview | 0 |
| POST | `/api/v1/crypto/portfolio/metrics` | Portfolio metrics | 1 |
| GET | `/api/v1/crypto/on-chain/{symbol}` | On-chain data | 1 |
| GET | `/api/v1/crypto/recommendations` | Recommendations | 1 |
| GET | `/api/v1/crypto/categories` | Categories list | 0 |
| GET | `/api/v1/crypto/networks` | Networks list | 0 |
| GET | `/api/v1/crypto/education` | Educational content | 0 |

### 19.4 Frontend

**Route:** `/crypto`  
**Component:** Market overview cards, asset table with filters, category selector  
**Auth:** Not required for browsing, required for portfolio/recommendations  

---

## 20. Tax-Loss Harvesting (v5.3)

### 20.1 Overview

Automated tax-loss harvesting analysis with wash sale rule tracking, IRS compliance, and year-end strategy planning.

### 20.2 Features

- **Harvesting Opportunities**: Identifies losing positions eligible for tax-loss harvesting
- **Wash Sale Tracking**: 30-day lookback/forward calendar with active window indicators
- **Tax Bracket Calculator**: Estimated savings at 0%, 15%, and 20% capital gains rates
- **Replacement Securities**: Suggests correlated alternatives to maintain market exposure
- **Year-End Strategy**: Comprehensive end-of-year tax planning
- **IRS Rules Reference**: Wash sale rule, $3,000 annual limit, capital gains rates, best practices

### 20.3 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| POST | `/api/v1/tax-harvesting/opportunities` | Find opportunities | 2 |
| POST | `/api/v1/tax-harvesting/record-harvest` | Record a harvest | 0 |
| POST | `/api/v1/tax-harvesting/check-wash-sale` | Check wash sale | 0 |
| GET | `/api/v1/tax-harvesting/wash-sale-calendar` | Wash sale calendar | 0 |
| POST | `/api/v1/tax-harvesting/year-end-strategy` | Year-end plan | 2 |
| GET | `/api/v1/tax-harvesting/replacement-securities/{symbol}` | Alternatives | 1 |
| GET | `/api/v1/tax-harvesting/rules` | IRS rules reference | 0 |

### 20.4 Frontend

**Route:** `/tax`  
**Component:** Summary cards, bracket selector, opportunities list, wash sale calendar, rules reference  
**Auth:** Required  

---

## 21. Custom Strategy Creator & Community (v5.3)

### 21.1 Overview

Users can build custom investment strategies by selecting up to 4 KPIs from the database, setting thresholds, and optionally publishing them for the community.

### 21.2 Features

- **KPI Picker**: Searchable/filterable grid of all available KPIs (fundamental, technical, risk, sentiment, growth, valuation)
- **Strategy Builder**: 3-step wizard — Name & Describe → Select KPIs (max 4) → Review & Save
- **Conditions**: Operator (>, <, >=, <=, between, equals) + numeric threshold per KPI
- **Visibility Toggle**: Private or Published (community)
- **My Strategies**: Management view with edit, publish/unpublish, delete
- **Community Browse**: Filter by category, sort by popular/recent/alphabetical
- **Integration**: Custom strategies integrate with the existing Strategy-First Flow and alignment engine

### 21.3 Database Models

- `KPIDefinition` — all selectable metrics (35+ pre-seeded)
- `CustomStrategy` — user-created strategies
- `StrategyKPISelection` — links KPIs to strategies (max 4 per strategy)

### 21.4 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| GET | `/api/v1/kpis` | List all KPIs (filterable) | 0 |
| GET | `/api/v1/kpis/{id}` | KPI detail | 0 |
| POST | `/api/v1/strategies/custom` | Create custom strategy | 5 |
| GET | `/api/v1/strategies/custom` | List user's strategies | 0 |
| GET | `/api/v1/strategies/custom/{id}` | Strategy detail | 0 |
| PATCH | `/api/v1/strategies/custom/{id}` | Update strategy | 0 |
| DELETE | `/api/v1/strategies/custom/{id}` | Delete strategy | 0 |
| POST | `/api/v1/strategies/custom/{id}/publish` | Toggle publish | 0 |
| GET | `/api/v1/strategies/community` | Browse community strategies | 0 |

### 21.5 Frontend

**Create Route:** `/strategies/create` — 3-step wizard + My Strategies management  
**Community Route:** `/strategies/community` — Browse grid with category filters and sort  
**Auth:** Required for create/manage, browsing is public  

---

## 22. Strategy Detail Pages & Book Recommendations (v5.3)

### 22.1 Overview

Each strategy (system and custom) has a dedicated detail page with KPI criteria, explanations, and up to 3 recommended books with Amazon affiliate links.

### 22.2 Features

- **Strategy Detail Page**: Full description, KPI criteria table, risk/horizon/category metadata
- **Book Recommendations**: Up to 3 books per strategy with title, author, cover, description, Amazon link
- **Affiliate Tracking**: Click tracking for analytics
- **Admin Management**: CRUD for book recommendations per strategy

### 22.3 Database Models

- `StrategyBookRecommendation` — book links per strategy with display order and click count

### 22.4 API Endpoints

| Method | Endpoint | Description | Credits |
|--------|----------|-------------|---------|
| GET | `/api/v1/strategies/{id}/books` | Get book recommendations | 0 |
| POST | `/api/v1/strategies/{id}/books/{bookId}/click` | Track affiliate click | 0 |
| POST | `/api/v1/admin/strategies/{id}/books` | Add book (admin) | 0 |
| PATCH | `/api/v1/admin/strategies/{id}/books/{bookId}` | Update book (admin) | 0 |
| DELETE | `/api/v1/admin/strategies/{id}/books/{bookId}` | Remove book (admin) | 0 |

### 22.5 Frontend

**Route:** `/strategies/[slug]` — Dynamic detail page with StrategyDetailClient component  
**Auth:** Not required for viewing  

---

