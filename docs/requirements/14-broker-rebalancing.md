<!-- Part of Requirements Specification v7.0.0 -->
<!-- See [Index](README.md) for full table of contents -->

# 📦 v7.0 — Live Broker Integration, Unified Portfolio & Autonomous Rebalancing

**Version:** 7.0.0  
**Status:** Planning  
**Created:** February 9, 2026  
**Depends on:** v6.0 §3 (SnapTrade scaffolding), v5.3 §9.3 (rebalancing rules)

---

## Table of Contents

1. [Overview](#1-overview)
2. [SnapTrade Activation & Webhook System](#2-snaptrade-activation--webhook-system)
3. [Unified Multi-Asset Portfolio View](#3-unified-multi-asset-portfolio-view)
4. [Strategy-Driven Order Execution](#4-strategy-driven-order-execution)
5. [Autonomous Rebalancing Agent](#5-autonomous-rebalancing-agent)
6. [User Rebalancing Preferences](#6-user-rebalancing-preferences)
7. [Database Changes](#7-database-changes)
8. [API Endpoints (New & Modified)](#8-api-endpoints-new--modified)
9. [Frontend Changes](#9-frontend-changes)
10. [Security & Compliance](#10-security--compliance)
11. [Testing Requirements](#11-testing-requirements)
12. [Implementation Phases](#12-implementation-phases)

---

## 1. Overview

### 1.1 Vision

Enable users to connect their real brokerage accounts (Robinhood, Alpaca, Interactive Brokers, Fidelity, Schwab, Webull, Coinbase, Kraken, etc.) and from our platform:

1. **See everything** — unified view of all positions (stocks, options, crypto) including positions the user had before connecting
2. **Trade from insight** — execute orders based on portfolio selection or individual stock analysis
3. **Stay aligned** — an autonomous rebalancing agent monitors portfolios against strategies and acts on events (news, earnings) and schedules (daily/weekly/monthly)
4. **Stay in control** — users configure exactly how the rebalancer behaves: ask first, auto-suggest, or fully autonomous

### 1.2 Scope vs v6.0

v6.0 §3 defined the SnapTrade adapter scaffolding (code-complete, dormant). This spec adds:

| v6.0 §3 (Done) | v7.0 (New) |
|---|---|
| SnapTrade adapter + routes | SnapTrade webhook endpoint + OAuth callback |
| Broker connection UI | OAuth redirect flow completion |
| Paper trading simulator | — (already working) |
| Basic positions/orders display | Unified multi-asset portfolio (stocks + options + crypto + untracked) |
| `user_secret` column | Fernet encryption at rest |
| — | Strategy-driven order execution from analysis/portfolio pages |
| — | Rebalancing Agent (autonomous, event-driven) |
| — | 3 rebalancing modes (manual / semi-auto / full-auto) |
| — | Substitution engine (find replacement positions) |
| — | User rebalancing preferences model |
| — | Portfolio sync service (webhook-driven real-time sync) |

### 1.3 Supported Brokerages (via SnapTrade)

| Brokerage | Slug | Region | Trading | Options | Crypto |
|---|---|---|---|---|---|
| Robinhood | `ROBINHOOD` | US/UK | ✅ | ✅ | — |
| Alpaca | `ALPACA` | US | ✅ | ✅ | — |
| Alpaca Paper | `ALPACA-PAPER` | US | ✅ | ✅ | — |
| Interactive Brokers | `INTERACTIVE-BROKERS-FLEX` | International | ✅ | ✅ | — |
| Fidelity | `FIDELITY` | US | ✅ | — | — |
| E\*Trade | `ETRADE` | US | ✅ | ✅ | — |
| Schwab | `SCHWAB` | US | ✅ | — | — |
| Webull | `WEBULL` | US/CA | ✅ | — | — |
| Questrade | `QUESTRADE` | Canada | ✅ | — | — |
| Coinbase | `COINBASE` | International | — | — | ✅ |
| Kraken | `KRAKEN` | International | — | — | ✅ |
| Binance | `BINANCE` | EU/AU/CA/UK | — | — | ✅ |
| + 26 more | — | — | varies | varies | varies |

> ⚠️ **Trading 212 is NOT supported** by SnapTrade. Users on Trading 212 can use read-only portfolio import or paper trading.

---

## 2. SnapTrade Activation & Webhook System

### 2.1 User Stories

| ID | As a... | I want to... | So that... |
|---|---|---|---|
| WH-001 | User | Complete broker OAuth and return to our app | My connection is confirmed seamlessly |
| WH-002 | System | Receive real-time webhook events from SnapTrade | Connections and holdings stay in sync |
| WH-003 | System | Verify webhook signatures (HMAC SHA-256) | Spoofed webhooks are rejected |
| WH-004 | System | Encrypt user_secret at rest | Credentials are secure even if DB is compromised |
| WH-005 | System | Auto-mark connections as broken/fixed | Users see accurate connection status |

### 2.2 Acceptance Criteria

- [x] **AC-WH-001:** `POST /api/v1/broker/webhook` endpoint handles all SnapTrade webhook events
- [x] **AC-WH-002:** Webhook signature verified via HMAC SHA-256 with `SNAPTRADE_CONSUMER_KEY` (`Signature` header, base64-encoded, JSON payload with sorted keys); reject if invalid or `eventTimestamp` > 300s old
- [x] **AC-WH-003:** `CONNECTION_ADDED` event sets `broker_connections.connection_status = connected`, stores `brokerage_authorization_id`
- [x] **AC-WH-004:** `CONNECTION_BROKEN` event sets `connection_status = error`, stores error message
- [x] **AC-WH-005:** `CONNECTION_FIXED` event sets `connection_status = connected`, clears error
- [x] **AC-WH-006:** `ACCOUNT_HOLDINGS_UPDATED` event triggers portfolio sync for that account
- [x] **AC-WH-007:** Frontend callback page `/broker/callback/` reads `authorizationId` from URL/postMessage, updates UI
- [x] **AC-WH-008:** `provider_user_secret` column encrypted with Fernet (key from `ENCRYPTION_KEY` env var)
- [x] **AC-WH-009:** All SnapTrade API calls use encrypted/decrypted secrets transparently
- [x] **AC-WH-010:** Webhook endpoint returns 200 within 5s to prevent SnapTrade retries

### 2.3 Webhook Events Handled

| Event | Action |
|---|---|
| `USER_REGISTERED` | Log — user was registered server-side |
| `CONNECTION_ATTEMPTED` | Log result (success/failure/invalid credentials) |
| `CONNECTION_ADDED` | Mark connection active, trigger initial portfolio sync |
| `CONNECTION_DELETED` | Soft-delete connection row |
| `CONNECTION_BROKEN` | Mark connection as error, notify user |
| `CONNECTION_FIXED` | Mark connection as connected, trigger sync |
| `NEW_ACCOUNT_AVAILABLE` | Create/update account_id on connection row |
| `ACCOUNT_HOLDINGS_UPDATED` | Trigger portfolio sync (positions, balances, orders) |
| `ACCOUNT_TRANSACTIONS_UPDATED` | Sync transaction history |

### 2.4 Configuration (New Environment Variables)

```bash
# Required for webhook signature verification
SNAPTRADE_CLIENT_ID=your_client_id
SNAPTRADE_CONSUMER_KEY=your_consumer_key

# Required for credential encryption at rest
ENCRYPTION_KEY=your-fernet-key-base64

# Webhook (public URL SnapTrade calls — note: api. subdomain)
SNAPTRADE_WEBHOOK_URL=https://api.strategy-investor.com/api/v1/broker/webhook

# OAuth redirect after user connects broker
SNAPTRADE_REDIRECT_URI=https://strategy-investor.com/broker/callback/
```

---

## 3. Unified Multi-Asset Portfolio View

### 3.1 User Stories

| ID | As a... | I want to... | So that... |
|---|---|---|---|
| UP-001 | User | See all my broker positions in one unified view | I don't need to switch between apps |
| UP-002 | User | See my stocks, options, and crypto in separate tabs | Each asset class is organized clearly |
| UP-003 | User | See positions I had before connecting (untracked) | I have a complete picture |
| UP-004 | User | See which strategy each position belongs to | I know why I hold each stock |
| UP-005 | User | See real-time portfolio value synced from broker | My data is always current |

### 3.2 Acceptance Criteria

+ [x] **AC-UP-001:** Portfolio page shows 4 sub-tabs: Stocks, Options, Crypto, Untracked
+ [x] **AC-UP-002:** Positions synced from broker within 60s of `ACCOUNT_HOLDINGS_UPDATED` webhook
+ [x] **AC-UP-003:** Each position shows: symbol, quantity, avg cost, current price, market value, P&L, P&L%, strategy tag (if tracked)
+ [x] **AC-UP-004:** Positions not matching any portfolio/strategy are shown under "Untracked" with option to assign to a strategy
+ [x] **AC-UP-005:** Options positions show: symbol, type (call/put), strike, expiry, quantity, avg cost, current value, Greeks (if available)
+ [x] **AC-UP-006:** Crypto positions show: asset, quantity, avg cost, current price, 24h change, market value
+ [x] **AC-UP-007:** Summary cards: Total Portfolio Value, Day Change, Total P&L, Cash Available, Buying Power
+ [x] **AC-UP-008:** Allocation pie chart showing distribution across asset classes and sectors
+ [x] **AC-UP-009:** Background sync runs daily + on webhook events; manual "Refresh" button available (costs 1 credit)

### 3.3 Portfolio Sync Service

```python
class PortfolioSyncService:
    """Syncs positions, balances, and orders from connected broker accounts."""

    async def sync_account(self, connection: BrokerConnection) -> SyncResult:
        """
        Full sync for a single broker connection:
        1. GET /accounts/{accountId}/positions → upsert synced_positions
        2. GET /accounts/{accountId}/balances → update cash/buying_power
        3. GET /accounts/{accountId}/optionPositions → upsert option positions
        4. GET /accounts/{accountId}/orders → upsert recent orders
        5. Match positions to existing portfolios/strategies (by ticker)
        6. Flag unmatched positions as 'untracked'
        """

    async def sync_all_accounts(self, user_id: UUID) -> List[SyncResult]:
        """Sync all active connections for a user."""

    async def categorize_positions(self, positions: List) -> CategorizedPositions:
        """
        Split positions into:
        - stocks: symbol_type in ('cs', 'et', 'ad', 'ps')
        - options: symbol_type == 'option' or has strike/expiry
        - crypto: symbol_type == 'crypto'
        - untracked: not linked to any portfolio/strategy
        """
```

---

## 4. Strategy-Driven Order Execution

### 4.1 User Stories

| ID | As a... | I want to... | So that... |
|---|---|---|---|
| OE-001 | User | Click "Buy" on a stock analysis page and execute via my broker | I trade from insight without switching apps |
| OE-002 | User | Select a strategy and have it generate the buy orders | My portfolio matches the strategy allocation |
| OE-003 | User | See order impact preview before confirming | I know exactly what will happen |
| OE-004 | User | Execute orders as market, limit, stop, or stop-limit | I have full control over order types |
| OE-005 | User | See order status updates in real-time | I know when my order fills |

### 4.2 Acceptance Criteria

- [ ] **AC-OE-001:** "Trade" button on stock analysis page opens order form pre-filled with ticker
- [ ] **AC-OE-002:** "Apply Strategy" button on portfolio page generates batch orders to align with strategy target allocations
- [ ] **AC-OE-003:** Order confirmation modal shows: estimated cost, current balance, impact on allocation, commission estimate
- [ ] **AC-OE-004:** Supports order types: Market, Limit, Stop, StopLimit
- [ ] **AC-OE-005:** Supports time-in-force: Day, GTC, FOK, IOC
- [ ] **AC-OE-006:** Uses SnapTrade checked order flow: quote → impact → execute
- [ ] **AC-OE-007:** Fractional shares supported where broker allows
- [ ] **AC-OE-008:** Options order actions: BUY_TO_OPEN, BUY_TO_CLOSE, SELL_TO_OPEN, SELL_TO_CLOSE
- [ ] **AC-OE-009:** Crypto orders via dedicated SnapTrade crypto endpoint with asset pairs
- [ ] **AC-OE-010:** Order status webhook updates reflected in UI within 10s

### 4.3 Order Flow

```text
User Action (Analysis page / Portfolio page / Rebalancing Agent)
        │
        ▼
┌──────────────────┐
│ Order Request     │  ticker, side, qty, type, limit_price
│ (frontend form)   │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ GET /trade/quote  │  Get universalSymbolId + current price
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ POST /trade/impact│  Simulate order → estimated fills, fees, impact
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Confirmation UI   │  Show impact to user (skip for full-auto rebalance)
└────────┬─────────┘
         │  User confirms
         ▼
┌──────────────────┐
│ POST /trade/{id}  │  Execute the checked order
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Webhook: ORDER_*  │  Status updates → UI notification
└──────────────────┘
```

---

## 5. Autonomous Rebalancing Agent

### 5.1 User Stories

| ID | As a... | I want to... | So that... |
|---|---|---|---|
| RA-001 | User | Have an AI agent monitor my portfolio alignment | I don't need to manually check drift |
| RA-002 | User | Choose how the agent handles misaligned positions | I stay in control of my risk |
| RA-003 | User | Get notified when a position no longer fits my strategy | I can decide what to do |
| RA-004 | User | Have the agent suggest replacement positions | I don't need to research substitutes myself |
| RA-005 | User | Have the agent auto-rebalance on a schedule | My portfolio stays optimized hands-free |
| RA-006 | User | Configure rebalancing to trigger on news events | I react to market changes quickly |
| RA-007 | User | Choose to just close a bad position and hold cash | I'm not forced to always be fully invested |

### 5.2 Acceptance Criteria

- [x] **AC-RA-001:** `RebalancingAgent` class in `src/agents/rebalancing_agent.py` implementing full drift detection + action pipeline
- [x] **AC-RA-002:** Agent calculates drift for each position: `abs(current_weight - target_weight)` and flags positions exceeding user's threshold (default 5%)
- [ ] **AC-RA-003:** Agent evaluates position suitability against strategy criteria (fundamental, technical, sentiment) using existing agents
- [x] **AC-RA-004:** Three rebalancing modes:
  - **Manual**: Show drift + suggestions → user approves each trade individually
  - **Semi-auto**: Agent finds best substitute positions → presents batch for user approval
  - **Full-auto**: Agent executes rebalance trades automatically (requires explicit user opt-in)
- [ ] **AC-RA-005:** Scheduled triggers: daily (market close), weekly (Friday close), monthly (last trading day)
- [ ] **AC-RA-006:** Event triggers: news signal (strong_buy/strong_sell from NewsSignalService), earnings surprise (from EarningsMonitor), sentiment divergence, price alert breach
- [ ] **AC-RA-007:** Substitution engine: when a position is flagged for removal, the agent:
  1. Queries existing screening agents (AssetFinder) with the strategy's criteria
  2. Runs fundamental + sentiment analysis on candidates
  3. Ranks by strategy fit score
  4. Presents top 3 substitutes (semi-auto) or picks best (full-auto)
- [x] **AC-RA-008:** "Close and hold cash" action: sells position, does NOT reinvest, adjusts target_allocation to reflect cash
- [x] **AC-RA-009:** All rebalance actions logged to `rebalance_actions` table with reason, old/new positions, drift amount, mode used
- [ ] **AC-RA-010:** Rebalance credits: 15 credits per auto-rebalance cycle (already defined in `CREDIT_COSTS`)
- [ ] **AC-RA-011:** Agent respects rate limits: max 1 trade/second per account (SnapTrade soft limit)
- [x] **AC-RA-012:** Dry-run mode: generate rebalance plan without executing (always available, 0 credits)

### 5.3 Agent Architecture

```python
class RebalancingAgent:
    """
    Autonomous portfolio rebalancing agent.

    Monitors portfolio drift, evaluates position suitability,
    and executes rebalancing based on user preferences.
    """

    async def analyze_portfolio(self, portfolio_id: int) -> RebalanceAnalysis:
        """
        1. Load portfolio positions + strategy target_allocation
        2. Calculate current weights from live prices
        3. Compute drift per position
        4. Flag positions exceeding drift threshold
        5. Evaluate flagged positions against strategy criteria
        6. Return analysis with recommendations
        """

    async def find_substitutes(
        self, ticker: str, strategy: Strategy, count: int = 3
    ) -> List[SubstituteCandidate]:
        """
        Use AssetFinder + FundamentalAnalyst + SentimentScout
        to find replacement positions matching strategy criteria.
        """

    async def execute_rebalance(
        self, plan: RebalancePlan, mode: RebalanceMode
    ) -> RebalanceResult:
        """
        Execute a rebalance plan:
        - MANUAL: Create notifications only
        - SEMI_AUTO: Present plan for batch approval
        - FULL_AUTO: Execute trades via BrokerAggregator
        """

    async def check_event_triggers(self, portfolio_id: int) -> List[EventTrigger]:
        """
        Check for events that should trigger rebalancing:
        - NewsSignalService: strong_buy/strong_sell signals
        - EarningsMonitor: earnings surprises
        - SentimentScout: panic/euphoria detection
        - Price alerts: breach of stop-loss or take-profit
        """
```

### 5.4 Rebalance Decision Flow

```text
Trigger (Schedule / Event / Manual)
        │
        ▼
┌──────────────────────────────────┐
│ 1. Load Portfolio + Strategy     │
│    Current positions + targets   │
└────────────┬─────────────────────┘
             │
             ▼
┌──────────────────────────────────┐
│ 2. Calculate Drift               │
│    For each position:            │
│    drift = |current% - target%|  │
│    Flag if drift > threshold     │
└────────────┬─────────────────────┘
             │
             ▼
┌──────────────────────────────────┐
│ 3. Evaluate Suitability          │
│    For flagged positions:        │
│    - Still meets strategy KPIs?  │
│    - Sentiment still positive?   │
│    - Fundamentals degraded?      │
└────────────┬─────────────────────┘
             │
        ┌────┴────┐
        │         │
   Suitable    Unsuitable
        │         │
        ▼         ▼
┌────────────┐ ┌──────────────────────────────┐
│ Resize to  │ │ 4. User preference:          │
│ target %   │ │    a) Find substitute → Buy  │
│ (trim/add) │ │    b) Auto-find best → Buy   │
└────────────┘ │    c) Close → Hold cash      │
               └──────────────────────────────┘
                          │
                     ┌────┴────┐────────┐
                     │         │        │
                  Manual   Semi-auto  Full-auto
                     │         │        │
                     ▼         ▼        ▼
              ┌──────────┐ ┌────────┐ ┌─────────┐
              │Notify +  │ │Present │ │Execute  │
              │show drift│ │batch   │ │trades   │
              │in UI     │ │for     │ │directly │
              │          │ │approval│ │         │
              └──────────┘ └────────┘ └─────────┘
```

---

## 6. User Rebalancing Preferences

### 6.1 User Stories

| ID | As a... | I want to... | So that... |
|---|---|---|---|
| RP-001 | User | Set my rebalancing mode per portfolio | Some portfolios I want hands-on, others hands-off |
| RP-002 | User | Set my rebalancing frequency | I control how often the agent checks |
| RP-003 | User | Set my drift threshold | I define what "out of balance" means to me |
| RP-004 | User | Choose behavior for unsuitable positions | I decide: substitute, auto-find, or sell to cash |
| RP-005 | User | Enable/disable event-driven triggers | I control whether news/earnings trigger rebalancing |

### 6.2 Acceptance Criteria

- [x] **AC-RP-001:** `RebalancePreferences` model stored per portfolio (1:1 with Portfolio)
- [x] **AC-RP-002:** Settings UI on portfolio detail page under "Rebalancing" section
- [x] **AC-RP-003:** Mode selector: Manual / Semi-Auto / Full-Auto (default: Manual)
- [x] **AC-RP-004:** Frequency selector: Daily / Weekly / Monthly / Off (default: Weekly)
- [x] **AC-RP-005:** Drift threshold slider: 1%–20% (default: 5%)
- [x] **AC-RP-006:** Unsuitable position action: Ask me / Auto-find substitute / Sell to cash (default: Ask me)
- [x] **AC-RP-007:** Event triggers toggle: News signals ✅ / Earnings surprises ✅ / Sentiment divergence ✅ (default: all on)
- [x] **AC-RP-008:** Max single trade size: configurable dollar amount (default: no limit)
- [x] **AC-RP-009:** Sectors to exclude: optional list of sectors to never buy into
- [x] **AC-RP-010:** Full-auto requires explicit confirmation dialog with risk warning before enabling

---

## 7. Database Changes

### 7.1 Modified Tables

#### `broker_connections` — Add Fields

```python
# New columns
brokerage_authorization_id: str (nullable)   # From SnapTrade CONNECTION_ADDED webhook
last_webhook_at: datetime (nullable)         # Last webhook event received
webhook_error_count: int (default 0)         # Consecutive webhook failures
```

#### `portfolios` — Populate Existing Fields

```python
# These fields EXIST but are currently unused — they will now be populated:
target_allocation: JSON   # {"AAPL": 0.20, "MSFT": 0.15, ...} from strategy
rebalance_threshold: float  # From user preferences (default 0.05)
```

### 7.2 New Tables

#### `synced_positions` — Broker-Synced Positions

```python
class SyncedPosition(Base):
    __tablename__ = 'synced_positions'

    id: int (PK)
    user_id: UUID (FK → users.id, indexed)
    connection_id: int (FK → broker_connections.id)
    account_id: str                          # SnapTrade account ID
    symbol: str (indexed)                    # Ticker symbol
    symbol_type: str                         # cs, et, crypto, option, bnd, etc.
    quantity: Decimal
    avg_cost: Decimal (nullable)
    current_price: Decimal (nullable)
    market_value: Decimal (nullable)
    currency: str (default "USD")
    # Option-specific
    option_type: str (nullable)              # call, put
    strike_price: Decimal (nullable)
    expiry_date: date (nullable)
    # Tracking
    portfolio_id: int (FK → portfolios.id, nullable)  # NULL = untracked
    strategy_id: int (FK → strategies.id, nullable)
    is_tracked: bool (default False)         # True if linked to a portfolio
    last_synced_at: datetime
    created_at: datetime
    updated_at: datetime

    # Unique constraint: (connection_id, account_id, symbol)
```

#### `rebalance_preferences` — Per-Portfolio Preferences

```python
class RebalancePreferences(Base):
    __tablename__ = 'rebalance_preferences'

    id: int (PK)
    portfolio_id: int (FK → portfolios.id, unique)
    user_id: UUID (FK → users.id, indexed)
    mode: RebalanceMode (default MANUAL)         # manual, semi_auto, full_auto
    frequency: RebalanceFrequency (default WEEKLY) # daily, weekly, monthly, off
    drift_threshold: float (default 0.05)        # 5%
    unsuitable_action: UnsuitableAction (default ASK)  # ask, auto_substitute, sell_to_cash
    event_triggers: JSON (default {"news_signals": true, "earnings": true, "sentiment": true})
    max_trade_size: Decimal (nullable)           # Max $ per single trade, null = no limit
    excluded_sectors: JSON (default [])          # Sectors to never buy
    is_active: bool (default True)
    last_rebalance_at: datetime (nullable)
    created_at: datetime
    updated_at: datetime

class RebalanceMode(str, Enum):
    MANUAL = "manual"
    SEMI_AUTO = "semi_auto"
    FULL_AUTO = "full_auto"

class RebalanceFrequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    OFF = "off"

class UnsuitableAction(str, Enum):
    ASK = "ask"
    AUTO_SUBSTITUTE = "auto_substitute"
    SELL_TO_CASH = "sell_to_cash"
```

#### `rebalance_actions` — Audit Log

```python
class RebalanceAction(Base):
    __tablename__ = 'rebalance_actions'

    id: int (PK)
    portfolio_id: int (FK → portfolios.id, indexed)
    user_id: UUID (FK → users.id, indexed)
    trigger_type: str                        # scheduled, event_news, event_earnings, manual
    trigger_detail: JSON (nullable)          # E.g., {"signal": "strong_sell", "ticker": "AAPL"}
    mode_used: RebalanceMode
    # What happened
    action_type: str                         # resize, substitute, close_to_cash, add_position
    old_ticker: str (nullable)
    new_ticker: str (nullable)
    old_weight: float (nullable)
    new_weight: float (nullable)
    drift_amount: float (nullable)
    shares_traded: Decimal (nullable)
    trade_value: Decimal (nullable)
    order_id: str (nullable)                 # Broker order ID
    # Result
    status: str                              # planned, pending_approval, executing, completed, failed, cancelled
    reason: str                              # Human-readable explanation
    created_at: datetime
    completed_at: datetime (nullable)
```

### 7.3 New Enums (PostgreSQL)

```sql
CREATE TYPE rebalancemode AS ENUM ('manual', 'semi_auto', 'full_auto');
CREATE TYPE rebalancefrequency AS ENUM ('daily', 'weekly', 'monthly', 'off');
CREATE TYPE unsuitableaction AS ENUM ('ask', 'auto_substitute', 'sell_to_cash');
```

---

## 8. API Endpoints (New & Modified)

### 8.1 Webhook & OAuth

| Method | Endpoint | Description | Auth | Credits |
|---|---|---|---|---|
| POST | `/api/v1/broker/webhook` | SnapTrade webhook receiver | HMAC signature | 0 |
| GET | `/api/v1/broker/callback` | OAuth callback (returns redirect info) | Bearer | 0 |

### 8.2 Portfolio Sync

| Method | Endpoint | Description | Auth | Credits |
|---|---|---|---|---|
| POST | `/api/v1/portfolios/{id}/sync` | Trigger manual portfolio sync from broker | Bearer | 1 |
| GET | `/api/v1/portfolios/{id}/positions/synced` | Get synced positions (stocks/options/crypto/untracked) | Bearer | 0 |
| PATCH | `/api/v1/portfolios/positions/{id}/assign` | Assign untracked position to a portfolio/strategy | Bearer | 0 |

### 8.3 Order Execution

| Method | Endpoint | Description | Auth | Credits |
|---|---|---|---|---|
| POST | `/api/v1/broker/orders/quote` | Get quote + universalSymbolId | Bearer | 0 |
| POST | `/api/v1/broker/orders/impact` | Preview order impact | Bearer | 0 |
| POST | `/api/v1/broker/orders/execute` | Execute checked order | Bearer | 5 |
| POST | `/api/v1/broker/orders/batch` | Execute batch orders (for rebalancing) | Bearer | 5/order |

### 8.4 Rebalancing

| Method | Endpoint | Description | Auth | Credits |
|---|---|---|---|---|
| GET | `/api/v1/portfolios/{id}/rebalance/analysis` | Analyze drift + suitability (dry run) | Bearer | 0 |
| POST | `/api/v1/portfolios/{id}/rebalance/execute` | Execute rebalance plan | Bearer | 15 |
| GET | `/api/v1/portfolios/{id}/rebalance/history` | Get rebalance action history | Bearer | 0 |
| GET | `/api/v1/portfolios/{id}/rebalance/substitutes/{ticker}` | Find substitute positions for a ticker | Bearer | 3 |

### 8.5 Preferences

| Method | Endpoint | Description | Auth | Credits |
|---|---|---|---|---|
| GET | `/api/v1/portfolios/{id}/rebalance/preferences` | Get rebalance preferences | Bearer | 0 |
| PUT | `/api/v1/portfolios/{id}/rebalance/preferences` | Update rebalance preferences | Bearer | 0 |

---

## 9. Frontend Changes

### 9.1 Broker Page Enhancements

- OAuth callback page: `/broker/callback/` — handles SnapTrade redirect, shows success/error, auto-closes
- Connection status badges: green (connected), red (broken), yellow (pending)
- "Reconnect" button for broken connections

### 9.2 Portfolio Page — Unified View

```text
┌─────────────────────────────────────────────────────────────────┐
│ My Growth Portfolio                    [⟳ Sync] [📤 Export ▾]  │
│                                                                  │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐           │
│ │ $145,230 │ │ +$2,340  │ │ +12.4%   │ │ $8,770   │           │
│ │ Total    │ │ Day Chg  │ │ Total P&L│ │ Cash     │           │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘           │
│                                                                  │
│ ┌─Stocks─┐ ┌─Options─┐ ┌─Crypto─┐ ┌─Untracked─┐              │
│ │ ██████ │ │         │ │        │ │           │               │
│ └────────┘ └─────────┘ └────────┘ └───────────┘              │
│                                                                  │
│ STOCKS (12 positions)                                           │
│ ┌─────────────────────────────────────────────────────────────┐│
│ │ Symbol │ Qty  │ Avg Cost │ Price  │ Value   │ P&L%  │ Drift││
│ │ AAPL   │ 50   │ $142.50  │$185.30 │ $9,265  │+30.0% │ +2.1%││
│ │ MSFT   │ 30   │ $310.00  │$420.15 │$12,605  │+35.5% │ ⚠+6.3%│
│ │ ...    │      │          │        │         │       │      ││
│ └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│ ┌─ Rebalancing ──────────────────────────────────────────────┐ │
│ │ Mode: [Semi-Auto ▾]  Frequency: [Weekly ▾]  Drift: [5% ▾]│ │
│ │ Unsuitable: [Auto-find substitute ▾]                       │ │
│ │ Event triggers: ☑ News  ☑ Earnings  ☑ Sentiment            │ │
│ │                                                             │ │
│ │ ⚠ 2 positions drifted >5%  [View Analysis] [Rebalance Now]│ │
│ └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### 9.3 Analysis Page — Trade Button

- "Trade" button next to stock ticker in analysis view
- Opens order form modal pre-filled with ticker + recommended action (from AI signal)
- Order type selector: Market / Limit / Stop / StopLimit
- Quantity input with "Max" button (calculates from buying power)
- Impact preview panel before confirmation

### 9.4 New Frontend API Methods

```typescript
// Portfolio sync
portfolioApi.syncFromBroker(portfolioId: number)
portfolioApi.getSyncedPositions(portfolioId: number)
portfolioApi.assignPosition(positionId: number, portfolioId: number, strategyId?: number)

// Order execution
brokerApi.getQuote(ticker: string, accountId: string)
brokerApi.getOrderImpact(order: OrderRequest)
brokerApi.executeOrder(tradeId: string)
brokerApi.executeBatch(orders: OrderRequest[])

// Rebalancing
rebalanceApi.getAnalysis(portfolioId: number)
rebalanceApi.execute(portfolioId: number, plan: RebalancePlan)
rebalanceApi.getHistory(portfolioId: number)
rebalanceApi.getSubstitutes(portfolioId: number, ticker: string)
rebalanceApi.getPreferences(portfolioId: number)
rebalanceApi.updatePreferences(portfolioId: number, prefs: RebalancePreferences)
```

---

## 10. Security & Compliance

### 10.1 SnapTrade Trading Constraints Declaration

> **Regulatory notice:** The following constraints were declared to SnapTrade during application registration and **must** be enforced in the implementation.

Users must explicitly opt-in to automated trading via a **3-tier system**:

1. **Manual** — Notifications only; user approves each trade individually
2. **Semi-Auto** — System suggests batch trades; user reviews and approves before execution
3. **Full-Auto** — Requires explicit confirmation dialog with risk warning; user must acknowledge risks before enabling

**Safeguards (all mandatory):**

| Safeguard | Default | Configurable | Implementation |
|---|---|---|---|
| Max single trade size | No limit | ✅ Per-user dollar amount | `RebalancePreferences.max_trade_size` |
| Drift threshold | 5% | ✅ 1%–20% slider | `RebalancePreferences.drift_threshold` |
| Per-account rate limit | 1 trade/sec | ❌ Fixed (SnapTrade limit) | `BrokerAggregator` throttle |
| Kill switch | Off | ✅ Instant toggle | `RebalancePreferences.is_active = False` |
| Full audit trail | Always on | ❌ Cannot disable | `rebalance_actions` table |
| Dry-run mode | Available | ✅ Always free (0 credits) | `/rebalance/analysis` endpoint |
| Sector exclusion list | Empty | ✅ Per-user | `RebalancePreferences.excluded_sectors` |

**Order execution flow (enforced for all trades):**

```text
Quote → Impact Preview → User Confirmation → Execute
```

All order execution uses the **SnapTrade checked order flow**: the system obtains a quote, shows the user an impact preview (estimated fills, fees, portfolio impact), requires explicit confirmation (skipped only for Full-Auto mode with prior opt-in), and only then executes.

**Platform disclaimer:**
The platform does **not** provide investment advice — it offers AI-powered analysis tools that users configure according to their own strategy preferences.

### 10.2 Acceptance Criteria — Trading Constraints

- [x] **AC-TC-001:** No trade is executed without the user having opted into at least Manual mode
- [x] **AC-TC-002:** Full-Auto mode shows a risk warning dialog with checkbox: _"I understand that enabling full-auto mode will allow the system to execute trades on my behalf without individual confirmation"_
- [x] **AC-TC-003:** Kill switch (`is_active = False`) immediately halts all pending and future automated trades for that portfolio; in-flight orders are NOT cancelled (broker handles fill)
- [x] **AC-TC-004:** Max trade size enforced server-side — orders exceeding the limit are rejected with clear error message, not silently truncated
- [ ] **AC-TC-005:** Rate limiter enforces max 1 trade/second per account using token bucket algorithm
- [x] **AC-TC-006:** Every trade (manual, semi-auto, full-auto) creates a `rebalance_actions` row with: trigger_type, reason, old/new ticker, drift_amount, mode_used, order_id, status
- [x] **AC-TC-007:** Dry-run analysis endpoint returns full rebalance plan without executing any trades and costs 0 credits
- [ ] **AC-TC-008:** Sector exclusion list prevents the substitution engine from recommending positions in excluded GICS sectors
- [ ] **AC-TC-009:** Checked order flow enforced: `POST /orders/quote` → `POST /orders/impact` → `POST /orders/execute` — direct execute without prior impact call returns 400
- [ ] **AC-TC-010:** No endpoint or UI element implies investment advice; all analysis results include disclaimer: _"This is not investment advice. Past performance does not guarantee future results."_

### 10.3 Credential Security

- [ ] `provider_user_secret` encrypted with Fernet symmetric encryption
- [ ] `ENCRYPTION_KEY` stored in environment, never in code or git
- [ ] Secrets decrypted only at point of use (in SnapTradeAdapter), never cached in memory
- [ ] Webhook signature verified before processing any event
- [ ] All broker API calls over HTTPS with TLS 1.2+

### 10.4 SnapTrade Pre-Launch Checklist

- [ ] Handle broken/disabled connections gracefully (show status, offer reconnect)
- [ ] Implement exponential backoff for failed API calls
- [ ] Don't poll holdings more than 4x/day/user in background
- [ ] Activities endpoint: max once per account per 24 hours
- [ ] Respect `X-RateLimit-Remaining` headers
- [ ] Verify all webhook events and reject replays (>300s)

---

## 11. Testing Requirements

### 11.1 Unit Tests

- [x] `RebalancingAgent.analyze_portfolio` — drift calculation with known positions/targets
- [x] `RebalancingAgent.find_substitutes` — returns valid candidates matching strategy criteria
- [x] `PortfolioSyncService.categorize_positions` — correctly splits stocks/options/crypto
- [x] Fernet encryption/decryption round-trip for `user_secret`
- [x] Webhook signature verification (valid + invalid + replay)
- [x] Rebalance mode routing (manual → notify only, full_auto → execute)

### 11.2 Integration Tests

- [x] Full OAuth flow: connect → webhook → sync → display positions
- [x] Order execution: quote → impact → execute → status update
- [x] Rebalance cycle: trigger → analyze → plan → execute → log
- [x] Paper trading: same flow but via PaperTradingAdapter

### 11.3 Test Coverage Targets

- New code: ≥80% line coverage
- Rebalancing agent: ≥90% branch coverage (financial logic)
- Webhook handler: 100% event type coverage

---

## 12. Implementation Phases

### Phase 1 — SnapTrade Activation (Week 1)
1. Webhook endpoint + HMAC signature verification
2. OAuth callback frontend page
3. Fernet encryption for `user_secret`
4. Connection status sync from webhook events
5. **Requires:** SnapTrade API keys (register at snaptrade.com)

### Phase 2 — Portfolio Sync & Unified View (Week 2)
1. `PortfolioSyncService` — pull positions/balances/options/crypto
2. `synced_positions` table + migration
3. Position categorization (stocks/options/crypto/untracked)
4. Enhanced portfolio page with 4 sub-tabs
5. Background sync on webhook events + daily schedule

### Phase 3 — Order Execution (Week 3)
1. Checked order flow (quote → impact → execute)
2. "Trade" button on analysis page
3. "Apply Strategy" batch orders on portfolio page
4. Order confirmation modal with impact preview
5. Options + crypto order support

### Phase 4 — Rebalancing Agent (Week 4)
1. `RebalancingAgent` class with drift detection + suitability evaluation
2. Substitution engine using existing screening agents
3. Three rebalancing modes (manual/semi-auto/full-auto)
4. `rebalance_preferences` + `rebalance_actions` tables + migration
5. Rebalancing UI on portfolio page

### Phase 5 — Event Triggers & Polish (Week 5)
1. Scheduled rebalancing (Celery beat: daily/weekly/monthly)
2. Event-driven triggers (news signals, earnings, sentiment)
3. Notifications for rebalance events
4. Tests for full pipeline
5. SnapTrade pre-launch checklist compliance

---

**Document Version:** 7.0.0  
**Created:** February 9, 2026  
**Last Updated:** February 9, 2026  
**Maintainer:** Strategy Investor Team
