# User Guide — Strategy Investor

**Last Updated:** February 2026

---

## What Is Strategy Investor?

Strategy Investor is an AI-powered robo-advisor that helps you build, manage, and optimise investment portfolios. It combines multi-agent AI analysis with proven investment strategies to provide actionable insights — without requiring deep financial expertise.

---

## Getting Started

### 1. Create Your Account

1. Visit [strategy-investor.com](https://strategy-investor.com)
2. Click **Sign Up** and enter your email, name, and password
3. Verify your email via the confirmation link
4. (Optional) Enable **Two-Factor Authentication** in Settings for added security

### 2. Complete Your Profile

After signing in, you'll be prompted to set your **investor profile**:

- **Risk Tolerance** — Conservative, Moderate, or Aggressive
- **Investment Horizon** — Short-term (< 1 year), Medium (1–5 years), Long-term (5+ years)
- **Financial Goals** — Growth, Income, Preservation, or Balanced
- **Experience Level** — Beginner, Intermediate, or Advanced

This profile drives AI-powered strategy recommendations tailored to your situation.

---

## Core Features

### Strategies

Strategies are the foundation of your investment approach. Each strategy defines:

- **Investment philosophy** — e.g., Value Investing, Growth at Reasonable Price (GARP)
- **Stock universe** — which markets and sectors to consider
- **Key metrics (KPIs)** — which financial ratios matter most
- **Weighting rules** — how to score and rank potential investments

**Browse strategies:** Navigate to **Strategies → Explorer** to see all available strategies with descriptions, historical performance context, and difficulty ratings.

**Get recommendations:** Click **Find My Strategy** to receive AI-powered strategy recommendations based on your investor profile.

**Create custom strategies:** Advanced users can build their own strategies by selecting KPIs, setting weights, and defining custom stock universes.

### Portfolios

A portfolio is a collection of stock positions linked to a strategy.

**Create a portfolio:**
1. Go to **Portfolios → New Portfolio**
2. Name your portfolio and select a strategy
3. Add positions (ticker, shares, purchase price)

**AI Analysis:** Click **Analyze** on any portfolio to get:
- Strategy alignment score (how well your holdings match the strategy)
- Rebalancing suggestions
- Risk metrics (VaR, Sharpe ratio, diversification score)

**Rebalancing:** The platform suggests trades to realign your portfolio with its strategy when drift exceeds thresholds.

### Stock Analysis

Get deep AI-powered analysis on any stock:

1. Go to **Analysis** and enter a ticker symbol
2. Choose analysis depth:
   - **Quick** — key metrics and AI summary (5 seconds)
   - **Comprehensive** — full multi-agent analysis (30 seconds)

The comprehensive analysis includes:
- **Fundamental Analysis** — valuation models (DCF, DDM, Comparable), financial health ratios
- **Technical Analysis** — trend detection, support/resistance levels, 14 technical indicators
- **Sentiment Analysis** — news sentiment scoring, social media signals
- **AI Summary** — plain-English investment thesis with confidence score

### AI Committee

For major investment decisions, convene the **AI Committee**:

1. Go to **Committee → New Debate**
2. Enter a ticker and your question (e.g., "Should I invest in MSFT for 3 years?")
3. Multiple AI agents debate the question from different perspectives
4. Receive a consensus recommendation with supporting arguments

### AI Professor

Don't understand a financial concept? Ask the **AI Professor**:

1. While viewing any analysis, click the **?** icon next to any term
2. Or go to **Professor** and ask any finance question
3. Get clear, jargon-free explanations with real examples

---

## Market Tools

### Watchlist

Track stocks you're interested in:
- Add tickers to your watchlist
- Set **price alerts** (notify when a stock hits a target price)
- View real-time quotes and daily changes

### Market Overview

The **Market** page provides:
- Major index performance (S&P 500, NASDAQ, DOW)
- Sector heat map
- Top gainers and losers
- Market-moving news with AI sentiment signals

### Options Calculator

For options traders:
- **Black-Scholes pricing** — calculate theoretical option values
- **Greeks calculator** — Delta, Gamma, Theta, Vega, Rho
- **Strategy builder** — model multi-leg options strategies (spreads, straddles)

### Crypto Overview

Track cryptocurrency markets:
- Top assets by market cap
- Category performance
- On-chain data metrics

---

## Paper Trading

Practice trading without real money:

1. Go to **Trading → Paper Trading**
2. You start with a virtual balance
3. Place buy/sell orders at real market prices
4. Track your performance over time

Paper trading uses real market data but executes in a simulated environment, so there's zero financial risk.

---

## Reports and Exports

Generate professional reports:

- **PDF Reports** — Full analysis with charts for any stock or portfolio
- **Excel Export** — Raw data for your own analysis
- **CSV Export** — Position data for tax reporting or other tools

Access via **Reports** in the main navigation or the export button on any analysis.

---

## Tax Tools

The **Tax** section helps with tax-efficient investing:

- **Tax-Loss Harvesting** — identifies positions with unrealised losses that could offset gains
- **Wash Sale Tracking** — flags potential wash sale violations before you trade

---

## Subscription Tiers

| Feature              | Free     | Pro       | Enterprise |
|----------------------|----------|-----------|------------|
| Portfolios           | 1        | 10        | Unlimited  |
| AI Analyses / month  | 5        | 100       | Unlimited  |
| Committee Debates    | 1/month  | 20/month  | Unlimited  |
| Custom Strategies    | —        | 5         | Unlimited  |
| Real-time WebSocket  | —        | ✅        | ✅         |
| Export (PDF/Excel)   | —        | ✅        | ✅         |
| Priority Support     | —        | —         | ✅         |

Manage your subscription in **Settings → Billing**.

---

## Settings

### Account
- Update email, name, and password
- Enable/disable Two-Factor Authentication
- View login history

### Preferences
- Default strategy for new portfolios
- Notification settings (email, in-app, push)
- Theme (light/dark mode)
- AI provider preference (Gemini, Claude, or Grok)

### Connected Brokers
- Link your brokerage account via **SnapTrade** for live portfolio syncing
- View connected accounts and revoke access
- Supported brokers listed at connection time

---

## Troubleshooting

| Issue                              | Solution                                                |
|------------------------------------|---------------------------------------------------------|
| "Session expired" error            | Your token expired — log in again                       |
| AI analysis takes too long         | Complex analyses can take 30-60s; check connection      |
| Portfolio alignment shows 0%       | Ensure positions have valid tickers and purchase prices  |
| Real-time prices not updating      | WebSocket requires Pro subscription; check browser       |
| Export button greyed out           | Exports require Pro or Enterprise subscription          |

For further help, contact support with your **Request ID** (shown in error messages) for fast resolution.

---

## Keyboard Shortcuts

| Shortcut       | Action                    |
|----------------|---------------------------|
| `/`            | Focus search bar          |
| `Ctrl+K`       | Command palette           |
| `Ctrl+N`       | New portfolio             |
| `Esc`          | Close modal / panel       |

---

## Security Notes

- All API communication is encrypted via TLS 1.3
- Passwords are hashed with bcrypt (12 rounds)
- JWT tokens are short-lived (60 minutes) with Redis-backed blacklisting
- Optional 2FA via TOTP (Google Authenticator, Authy, etc.)
- Brokerage connections use OAuth 2.0 — we never see your broker password
