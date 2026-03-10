"""
Content API Routes

Serves marketing/editorial content for public and authenticated pages:
- Features descriptions
- FAQ entries (support + pricing)
- Learning center topics and articles
- API documentation reference
- Credit package definitions

All content is defined in code (single source of truth) rather than in the
frontend, so both the website and any future mobile app stay in sync.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


# ─── Features ────────────────────────────────────────────────────────────────

PLATFORM_FEATURES = [
    {
        "id": "ai-analysis",
        "title": "AI-Powered Analysis",
        "description": "Multi-agent AI system providing deep investment insights.",
        "badge": "AI",
        "highlights": [
            "Fundamental analysis: revenue, earnings, margins, valuations",
            "Technical analysis: chart patterns, moving averages, RSI, MACD",
            "Sentiment analysis: news, social media, analyst ratings",
            "Risk assessment: VaR, beta, correlation, drawdown analysis",
            "10+ valuation models including DCF, comparable analysis, and DDM",
        ],
    },
    {
        "id": "strategy-explorer",
        "title": "Strategy Explorer",
        "description": "Browse our pre-built investment strategies across all styles.",
        "badge": "NEW",
        "highlights": [
            "Value, growth, momentum, dividend, and income strategies",
            "Backtested performance with Sharpe ratio and max drawdown",
            "Risk-level categorization (conservative to aggressive)",
            "Strategy comparison side-by-side",
            "Create and share your own custom strategies",
        ],
    },
    {
        "id": "portfolio-management",
        "title": "Portfolio Management",
        "description": "Track, manage, and optimize your investment portfolios.",
        "badge": None,
        "highlights": [
            "Multi-portfolio support with real-time position tracking",
            "Performance attribution and benchmark comparison",
            "Sector & geographic allocation visualization",
            "Rebalancing recommendations based on target weights",
            "Gain/loss tracking with cost-basis accounting",
        ],
    },
    {
        "id": "options-trading",
        "title": "Options Trading",
        "description": "Professional options analytics with Black-Scholes pricing engine.",
        "badge": None,
        "highlights": [
            "Black-Scholes and binomial pricing models",
            "Greeks calculation: Delta, Gamma, Theta, Vega, Rho",
            "15+ strategy types: covered calls, iron condors, butterflies, spreads",
            "P&L visualization with interactive payoff diagrams",
            "Implied volatility surface analysis",
        ],
    },
    {
        "id": "cryptocurrency",
        "title": "Cryptocurrency",
        "description": "Comprehensive crypto portfolio tracking and analytics.",
        "badge": None,
        "highlights": [
            "50+ cryptocurrencies including Bitcoin, Ethereum, and altcoins",
            "Real-time price feeds and market cap data",
            "On-chain metrics and DeFi protocol analytics",
            "Crypto-specific risk metrics and correlation analysis",
            "Unified portfolio view across traditional and crypto assets",
        ],
    },
    {
        "id": "tax-loss-harvesting",
        "title": "Tax-Loss Harvesting",
        "description": "Optimize your tax efficiency with smart harvesting tools.",
        "badge": None,
        "highlights": [
            "Automatic identification of tax-loss harvesting opportunities",
            "Wash sale rule tracking (30-day window monitoring)",
            "Short-term vs. long-term capital gains classification",
            "Estimated tax savings calculation",
            "Tax lot selection optimization (FIFO, LIFO, specific lot)",
        ],
    },
    {
        "id": "risk-management",
        "title": "Risk Management",
        "description": "Advanced risk metrics to protect your investments.",
        "badge": None,
        "highlights": [
            "Value at Risk (VaR) at 95% and 99% confidence levels",
            "Monte Carlo simulation for portfolio projections",
            "Stress testing against historical crash scenarios",
            "Correlation matrix and diversification analysis",
            "Maximum drawdown tracking and recovery analysis",
        ],
    },
    {
        "id": "advanced-charts",
        "title": "Advanced Charts",
        "description": "Interactive charting with technical indicators and overlays.",
        "badge": "NEW",
        "highlights": [
            "Candlestick, line, area, and OHLC chart types",
            "40+ technical indicators and overlays",
            "Multi-timeframe analysis (1D to 10Y)",
            "Drawing tools: trendlines, Fibonacci, channels",
            "Side-by-side chart comparison",
        ],
    },
    {
        "id": "broker-integration",
        "title": "Broker Integration",
        "description": "Connect your brokerage account for seamless execution.",
        "badge": "NEW",
        "highlights": [
            "SnapTrade integration for US equities",
            "Place market, limit, and stop orders directly",
            "Real-time position sync from your broker",
            "Paper trading mode for practice",
            "Order history and execution tracking",
        ],
    },
    {
        "id": "ai-professor",
        "title": "AI Professor",
        "description": "Your personal AI tutor for investment education.",
        "badge": None,
        "highlights": [
            "Contextual explanations \u2014 click \u2139\ufe0f on any metric or concept",
            "Beginner-friendly explanations of complex financial topics",
            "Learning paths from basics to advanced strategies",
            "Interactive Q&A with examples and analogies",
            "Coverage of stocks, options, crypto, tax, and risk management",
        ],
    },
]

LANDING_FEATURES = [
    {
        "id": "ai-analysis",
        "title": "AI-Powered Analysis",
        "description": (
            "Get deep fundamental, technical, and sentiment analysis powered by advanced AI models."
        ),
    },
    {
        "id": "portfolio-management",
        "title": "Portfolio Management",
        "description": (
            "Track performance, manage positions, and rebalance portfolios "
            "with intelligent recommendations."
        ),
    },
    {
        "id": "options-trading",
        "title": "Options Trading",
        "description": (
            "Black-Scholes pricing, Greeks calculation, and 15+ strategy "
            "types including iron condors and spreads."
        ),
    },
    {
        "id": "crypto-support",
        "title": "Crypto Support",
        "description": (
            "Track Bitcoin, Ethereum, and 50+ cryptocurrencies with "
            "on-chain metrics and DeFi analytics."
        ),
    },
    {
        "id": "tax-loss-harvesting",
        "title": "Tax-Loss Harvesting",
        "description": (
            "Identify harvesting opportunities, track wash sales, and optimize your tax efficiency."
        ),
    },
    {
        "id": "risk-management",
        "title": "Risk Management",
        "description": (
            "Advanced risk metrics, VaR analysis, and portfolio stress "
            "testing to protect your investments."
        ),
    },
]


# ─── FAQ ─────────────────────────────────────────────────────────────────────

SUPPORT_FAQ = [
    {
        "category": "Account",
        "question": "How do I create an account?",
        "answer": (
            'Click "Get Started" on the homepage or visit the registration page. '
            "You'll need a valid email address and password. Account verification "
            "is sent via email."
        ),
    },
    {
        "category": "Account",
        "question": "How do I reset my password?",
        "answer": (
            'Click "Forgot Password" on the login page. Enter your email address '
            "and we'll send you a secure link to reset your password. The link "
            "expires after 1 hour."
        ),
    },
    {
        "category": "Account",
        "question": "How do I delete my account?",
        "answer": (
            'Go to Settings > Account and select "Delete Account." Your data will '
            "be permanently removed within 30 days. Active subscriptions will be "
            "cancelled. You can also email privacy@strategy-investor.com."
        ),
    },
    {
        "category": "Billing",
        "question": "How do I upgrade or change my plan?",
        "answer": (
            "Go to Billing in your dashboard sidebar. You can upgrade, downgrade, "
            "or cancel anytime. Upgrades take effect immediately; downgrades "
            "apply at the next billing cycle."
        ),
    },
    {
        "category": "Billing",
        "question": "What payment methods are accepted?",
        "answer": (
            "We accept Visa, Mastercard, American Express, and other major cards through Stripe."
        ),
    },
    {
        "category": "Billing",
        "question": "Can I get a refund?",
        "answer": (
            "Refund requests within 30 days of charge are evaluated case-by-case. "
            "Contact support with your account details and reason for the request."
        ),
    },
    {
        "category": "Platform",
        "question": "Is Strategy Investor a financial advisor?",
        "answer": (
            "No. Strategy Investor is an educational and informational platform. "
            "We are NOT a registered investment advisor, broker-dealer, or "
            "financial planner. All content is for educational purposes only. "
            "Please consult a qualified financial advisor before making investment "
            "decisions."
        ),
    },
    {
        "category": "Platform",
        "question": "How does the AI analysis work?",
        "answer": (
            "Our multi-agent AI system analyzes stocks across fundamental, "
            "technical, sentiment, and risk dimensions using advanced language "
            "models and financial algorithms. The system aggregates multiple "
            "signals into a comprehensive report with a confidence score."
        ),
    },
    {
        "category": "Platform",
        "question": "What data sources do you use?",
        "answer": (
            "We source market data from Financial Modeling Prep (FMP) for stock "
            "quotes, financials, and fundamentals. Cryptocurrency data is sourced "
            "from multiple providers. News is aggregated from financial news APIs."
        ),
    },
    {
        "category": "Platform",
        "question": "How do I connect my broker?",
        "answer": (
            "Go to the Broker page in your dashboard. Currently, we support "
            'SnapTrade for connecting to 20+ brokerages. Click "Connect Broker" '
            "and follow the OAuth flow to securely link your account. You can "
            "also use paper trading mode to practice."
        ),
    },
    {
        "category": "Security",
        "question": "Is my data secure?",
        "answer": (
            "Yes. All data is encrypted in transit (TLS/SSL) and at rest. "
            "Passwords are hashed with Argon2id, the most secure hashing "
            "algorithm available. We never store your credit card details \u2014 "
            "payment processing is handled by Stripe (PCI DSS Level 1). "
            "See our Privacy Policy for full details."
        ),
    },
    {
        "category": "Security",
        "question": "Do you sell my data?",
        "answer": (
            "No. We do not sell your personal information to third parties for "
            "any purpose. Your portfolio data, watchlists, and strategies are "
            "yours. See our Privacy Policy."
        ),
    },
]

PRICING_FAQ = [
    {
        "question": "Is there a free trial?",
        "answer": (
            "Yes! All paid plans include a 14-day free trial with full access "
            "to all features. No credit card required to start."
        ),
    },
    {
        "question": "Can I change plans later?",
        "answer": (
            "Absolutely. You can upgrade, downgrade, or cancel your plan at any "
            "time from your billing settings. Changes take effect at the next "
            "billing cycle."
        ),
    },
    {
        "question": "What payment methods do you accept?",
        "answer": (
            "We accept all major credit and debit cards through Stripe. "
            "Professional plan users can also request invoicing."
        ),
    },
    {
        "question": "Is my financial data safe?",
        "answer": (
            "Yes. We use bank-level encryption (TLS/SSL), never store credit "
            "card details, and implement strict access controls. See our "
            "Privacy Policy for full details."
        ),
    },
    {
        "question": "Do you provide investment advice?",
        "answer": (
            "No. Strategy Investor is an informational and educational platform. "
            "We are not a registered investment advisor. All analysis and "
            "recommendations are for educational purposes only. See our "
            "Investment Disclaimer."
        ),
    },
]


# ─── Learning Center ─────────────────────────────────────────────────────────

LEARN_TOPICS = [
    {
        "id": "portfolio-basics",
        "title": "Portfolio Basics",
        "description": "Learn the fundamentals of building and managing an investment portfolio",
        "icon": "ChartBar",
        "level": "beginner",
        "articles": [
            {
                "title": "What is a Portfolio?",
                "content": (
                    "A portfolio is a collection of financial investments like stocks, bonds, "
                    "commodities, cash, and cash equivalents. The main goal of a portfolio is "
                    "to achieve returns while managing risk through diversification.\n\n"
                    "**Key principles:**\n"
                    "- **Diversification** \u2014 Don\u2019t put all your eggs in one basket. "
                    "Spread investments across different asset classes, sectors, and geographies.\n"
                    "- **Asset allocation** \u2014 The mix of stocks, bonds, and other assets "
                    "determines ~90% of portfolio returns.\n"
                    "- **Rebalancing** \u2014 Periodically adjusting your holdings back to target "
                    "allocations as market values change."
                ),
                "readTime": "3 min",
            },
            {
                "title": "Understanding Risk vs. Return",
                "content": (
                    "The risk-return tradeoff is the balance between the desire for the lowest "
                    "possible risk and the highest possible returns.\n\n"
                    "**Measuring risk:**\n"
                    "- **Standard deviation** \u2014 How much returns fluctuate around the average.\n"
                    "- **Beta** \u2014 How much a stock moves relative to the market.\n"
                    "- **Maximum drawdown** \u2014 The largest drop from peak to trough.\n\n"
                    "**Types of risk:**\n"
                    "- **Market risk** (systematic) \u2014 Affects the entire market. "
                    "Cannot be diversified away.\n"
                    "- **Specific risk** (unsystematic) \u2014 Unique to a company or sector. "
                    "Can be reduced through diversification.\n"
                    "- **Inflation risk** \u2014 Your purchasing power erodes if returns "
                    "don\u2019t keep up with inflation."
                ),
                "readTime": "4 min",
            },
        ],
    },
    {
        "id": "valuation-models",
        "title": "Valuation Models",
        "description": "Understand how stocks are valued and what drives their prices",
        "icon": "Scales",
        "level": "intermediate",
        "articles": [
            {
                "title": "Price Ratios Explained",
                "content": (
                    "**P/E Ratio** \u2014 Price-to-Earnings compares a company\u2019s stock "
                    "price to its earnings per share. A high P/E may indicate the market "
                    "expects high growth.\n\n"
                    "**P/B Ratio** \u2014 Price-to-Book compares market value to book value. "
                    "Below 1.0 may indicate undervaluation.\n\n"
                    "**EV/EBITDA** \u2014 Enterprise Value to EBITDA normalizes for capital "
                    "structure differences. Useful for comparing companies with different "
                    "debt levels.\n\n"
                    "**PEG Ratio** \u2014 P/E divided by expected earnings growth rate. "
                    'A PEG of 1.0 is considered "fair value" by many analysts.\n\n'
                    "**Important:** No single ratio tells the full story. Always compare "
                    "within the same sector."
                ),
                "readTime": "5 min",
            },
            {
                "title": "Discounted Cash Flow (DCF)",
                "content": (
                    "DCF is the gold standard of intrinsic valuation. It estimates a "
                    "company\u2019s value based on its future cash flows, discounted back "
                    "to present value.\n\n"
                    "**Steps:**\n"
                    "1. **Project free cash flows** for 5\u201310 years\n"
                    "2. **Estimate terminal value** \u2014 the value beyond the projection "
                    "period\n"
                    "3. **Determine discount rate (WACC)** \u2014 reflects the riskiness of "
                    "the cash flows\n"
                    "4. **Sum all discounted cash flows** to get intrinsic value"
                ),
                "readTime": "6 min",
            },
        ],
    },
    {
        "id": "technical-analysis",
        "title": "Technical Analysis",
        "description": "Read charts, identify patterns, and understand momentum indicators",
        "icon": "ChartLineUp",
        "level": "intermediate",
        "articles": [
            {
                "title": "Moving Averages & Trends",
                "content": (
                    "Moving averages smooth out price data to identify the direction of "
                    "a trend.\n\n"
                    "**SMA (Simple Moving Average)** \u2014 Average of closing prices over "
                    "N periods. The 50-day and 200-day SMAs are the most watched.\n\n"
                    "**EMA (Exponential Moving Average)** \u2014 Gives more weight to recent "
                    "prices, making it more responsive.\n\n"
                    "**Golden Cross** \u2014 When the 50-day MA crosses above the 200-day MA "
                    "\u2014 a bullish signal.\n"
                    "**Death Cross** \u2014 When the 50-day MA crosses below the 200-day MA "
                    "\u2014 a bearish signal.\n\n"
                    "**Support & Resistance** \u2014 Price levels where buying/selling "
                    "pressure is concentrated. Breakouts above resistance or below "
                    "support often signal trend continuation."
                ),
                "readTime": "4 min",
            },
            {
                "title": "RSI, MACD & Volume",
                "content": (
                    "**RSI (Relative Strength Index)** \u2014 Ranges 0\u2013100. Above 70 = "
                    "overbought, below 30 = oversold. Divergences between RSI and price "
                    "can signal reversals.\n\n"
                    "**MACD (Moving Average Convergence Divergence)** \u2014 Calculated as "
                    "the 12-EMA minus the 26-EMA. A signal line (9-EMA of MACD) is used "
                    "for buy/sell triggers.\n\n"
                    "**Volume** \u2014 Confirms price moves. Rising price on rising volume = "
                    "strong trend. Rising price on falling volume = weak trend (possible "
                    "reversal).\n\n"
                    "**Key takeaway:** Combine indicators. No single indicator is "
                    "reliable alone."
                ),
                "readTime": "5 min",
            },
        ],
    },
    {
        "id": "risk-management",
        "title": "Risk Management",
        "description": "Protect your portfolio with proper risk management techniques",
        "icon": "ShieldCheck",
        "level": "beginner",
        "articles": [
            {
                "title": "Position Sizing & Stop Losses",
                "content": (
                    "**Position sizing** determines how much of your capital to allocate "
                    "to each trade.\n\n"
                    "**Rules of thumb:**\n"
                    "- Never risk more than 1\u20132% of total capital on a single trade\n"
                    "- Use the Kelly Criterion for optimal bet sizing\n\n"
                    "**Stop losses** limit downside:\n"
                    "- **Fixed percentage** \u2014 Exit if price drops X% (e.g., 7\u201310%)\n"
                    "- **Trailing stop** \u2014 Follows price up but locks in gains\n"
                    "- **Volatility-based** \u2014 Set stops at 2\u00d7 ATR (Average True Range) "
                    "below entry"
                ),
                "readTime": "4 min",
            },
        ],
    },
    {
        "id": "macro-economics",
        "title": "Macro Economics",
        "description": "How interest rates, inflation, and economic cycles affect markets",
        "icon": "Buildings",
        "level": "advanced",
        "articles": [
            {
                "title": "Interest Rates & Markets",
                "content": (
                    "**The Fed Funds Rate** is the most important interest rate in the "
                    "world. When it changes, everything changes.\n\n"
                    "**Impact on stocks:**\n"
                    "- Lower rates \u2192 cheaper borrowing \u2192 higher growth \u2192 stocks rise\n"
                    "- Higher rates \u2192 expensive borrowing \u2192 slower growth \u2192 stocks fall\n"
                    "- Growth stocks are more sensitive to rates than value stocks\n\n"
                    "**Impact on bonds:**\n"
                    "- Bond prices and yields move inversely\n"
                    "- Duration measures a bond\u2019s sensitivity to rate changes\n\n"
                    "**The yield curve** \u2014 Plots yields across maturities. An inverted "
                    "curve (short-term rates > long-term) has preceded every US recession "
                    "since 1970.\n\n"
                    "**Key data to watch:** CPI (inflation), Employment, GDP, PMI, "
                    "Fed meetings (FOMC)."
                ),
                "readTime": "5 min",
            },
        ],
    },
    {
        "id": "etfs-funds",
        "title": "ETFs & Index Funds",
        "description": "Low-cost, diversified investing through funds",
        "icon": "Coins",
        "level": "beginner",
        "articles": [
            {
                "title": "ETFs vs. Mutual Funds vs. Index Funds",
                "content": (
                    "**ETF (Exchange-Traded Fund)** \u2014 Trades on exchanges like a stock. "
                    "Low fees, tax efficient, intraday liquidity.\n\n"
                    "**Mutual Fund** \u2014 Priced once per day after market close. Some are "
                    "actively managed (higher fees).\n\n"
                    "**Index Fund** \u2014 Passively tracks an index (like the S&P 500). Can "
                    "be either ETF or mutual fund format.\n\n"
                    "**Popular index ETFs:** SPY (S&P 500), QQQ (Nasdaq 100), VTI (Total "
                    "Market), VXUS (International)."
                ),
                "readTime": "4 min",
            },
        ],
    },
]


# ─── API Docs Reference ─────────────────────────────────────────────────────

API_DOCS = {
    "endpoints": [
        {
            "method": "GET",
            "path": "/api/v1/market/overview",
            "description": "Market indices, sector performance, and market status",
        },
        {
            "method": "GET",
            "path": "/api/v1/market/quote/{symbol}",
            "description": "Real-time quote for a specific symbol",
        },
        {
            "method": "GET",
            "path": "/api/v1/strategies",
            "description": "List all available investment strategies",
        },
        {
            "method": "GET",
            "path": "/api/v1/strategies/{slug}",
            "description": "Strategy details with backtested performance",
        },
        {
            "method": "GET",
            "path": "/api/v1/portfolios",
            "description": "List your portfolios with positions and returns",
        },
        {
            "method": "POST",
            "path": "/api/v1/analysis/{symbol}",
            "description": "Run AI-powered fundamental and technical analysis",
        },
        {
            "method": "POST",
            "path": "/api/v1/options/price",
            "description": "Black-Scholes option pricing with Greeks",
        },
        {
            "method": "GET",
            "path": "/api/v1/crypto/prices",
            "description": "Cryptocurrency prices and market data",
        },
    ],
    "rate_limits": [
        {"plan": "Free", "requests_per_min": 30, "burst": 5},
        {"plan": "Starter", "requests_per_min": 100, "burst": 20},
        {"plan": "Professional", "requests_per_min": 1000, "burst": 200},
    ],
}


# ─── Credit Packages ─────────────────────────────────────────────────────────

CREDIT_PACKAGES = [
    {"credits": 100, "price": 5, "discount": 0, "popular": False},
    {"credits": 500, "price": 20, "discount": 20, "popular": True},
    {"credits": 1000, "price": 35, "discount": 30, "popular": False},
    {"credits": 5000, "price": 150, "discount": 40, "popular": False},
]


# ─── Pricing Feature Comparison ──────────────────────────────────────────────

PRICING_FEATURES = [
    {"label": "Portfolios", "free": "3", "starter": "10", "pro": "Unlimited"},
    {"label": "Strategy Explorer (all strategies)", "free": True, "starter": True, "pro": True},
    {"label": "Market data & news", "free": True, "starter": True, "pro": True},
    {"label": "Basic stock analysis", "free": True, "starter": True, "pro": True},
    {"label": "AI Professor learning center", "free": True, "starter": True, "pro": True},
    {"label": "AI-Powered deep analysis", "free": False, "starter": False, "pro": True},
    {"label": "Options pricing & Greeks", "free": False, "starter": False, "pro": True},
    {"label": "Cryptocurrency tracking", "free": False, "starter": False, "pro": True},
    {"label": "Tax-loss harvesting tools", "free": False, "starter": False, "pro": True},
    {"label": "Advanced charts & technicals", "free": False, "starter": True, "pro": True},
    {"label": "Broker integration (SnapTrade)", "free": False, "starter": False, "pro": True},
    {"label": "Custom strategy creation", "free": False, "starter": False, "pro": True},
    {"label": "Community strategies", "free": False, "starter": True, "pro": True},
    {"label": "Monte Carlo simulations", "free": False, "starter": False, "pro": True},
    {"label": "API access", "free": False, "starter": False, "pro": True},
    {"label": "Priority support", "free": False, "starter": False, "pro": True},
]


# ─── Endpoints ───────────────────────────────────────────────────────────────


@router.get("/features")
def get_features():
    """All platform features (for the /features page)."""
    return {"features": PLATFORM_FEATURES, "landing_features": LANDING_FEATURES}


@router.get("/faq/support")
def get_support_faq():
    """FAQ entries for the support page."""
    return {"faqs": SUPPORT_FAQ}


@router.get("/faq/pricing")
def get_pricing_faq():
    """FAQ entries for the pricing page."""
    return {"faqs": PRICING_FAQ}


@router.get("/learn")
def get_learn_topics():
    """Learning center topics and articles."""
    return {"topics": LEARN_TOPICS}


@router.get("/docs")
def get_api_docs():
    """API documentation reference data."""
    return API_DOCS


@router.get("/credit-packages")
def get_credit_packages():
    """Available credit packages with pricing."""
    return {"packages": CREDIT_PACKAGES}


@router.get("/pricing-features")
def get_pricing_features():
    """Feature comparison table for the pricing page."""
    return {"features": PRICING_FEATURES}
