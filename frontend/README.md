# Strategy Investor - Frontend

Modern React/Next.js frontend for the Strategy Investor AI-powered investment platform.

## Features

- 📊 **Dashboard** - Portfolio overview with real-time stats
- 🎯 **Strategy Explorer** - AI-powered strategy recommendations with expandable stock analysis
- 📈 **Advanced Analytics** - MetaTrader-like charting with 14 technical indicators
- 💰 **Portfolio Management** - Full CRUD with positions tracking and AI analysis
- 🔗 **Broker Integration** - SnapTrade Connection Portal (50+ brokerages) + Paper Trading
- 📉 **Deep Analysis** - Fundamental, technical, and sentiment analysis with AI verdict
- 📰 **News & AI Signals** - Market news, AI signal discovery, sentiment alerts
- 🤖 **AI Committee** - Multi-agent debate panel for investment decisions
- 📚 **AI Professor** - In-context financial concept explanations
- 💳 **Billing** - Stripe subscriptions and compute credits
- 📦 **Options Trading** - Black-Scholes pricing and strategy builder
- 🪙 **Cryptocurrency** - Track BTC, ETH, and 50+ cryptos
- 💰 **Tax Center** - Tax-loss harvesting opportunities
- 🔐 **Authentication** - Secure JWT-based auth with 2FA (TOTP), jurisdiction support
- 📖 **Learning Center** - Book recommendations per strategy category

## Design System (Mercury Style)

- **Primary Color**: Royal Aubergine (#720886)
- **Logo**: Custom SI hexagonal cube (purple for light mode, dark for dark mode)
- **Icons**: Phosphor Icons (regular weight)
- **Buttons**: Pill-shaped (rounded-full)
- **Border Radius**: 16px cards, 20px modals
- **Theme Support**: Light/Dark mode with smooth transitions

## Assets

- `/public/logo-purple.png` - Purple logo for light backgrounds
- `/public/logo-dark.png` - Dark logo for dark backgrounds

## Tech Stack

- **Framework**: Next.js 15.5.12 (App Router)
- **Language**: TypeScript (strict — zero `any` in production code)
- **Type System**: 130+ interfaces in `types/api.ts` mirroring backend Pydantic schemas; 148 API functions with explicit return types
- **Styling**: Tailwind CSS
- **Icons**: @phosphor-icons/react
- **State**: Zustand + TanStack React Query v5
- **Forms**: React Hook Form + Zod
- **Charts**: Recharts (lazy-loaded via dynamic imports)
- **Animations**: Framer Motion

## Getting Started

### Prerequisites

- Node.js 18.17 or later
- npm or yarn

### Installation

```bash
# Install dependencies
npm install

# Copy environment file
cp .env.example .env.local

# Edit .env.local with your API URL
```

### Development

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000)

### Production Build

```bash
npm run build
```

This creates a static export in the `out/` folder, ready for deployment to Hostinger.

## Deployment to Hostinger

See [DEPLOYMENT.md](../DEPLOYMENT.md) for detailed instructions.

Quick steps:
1. Run `npm run build`
2. Upload `out/` folder contents to Hostinger's `public_html/`
3. Configure SSL and `.htaccess`

## Project Structure

```
frontend/
├── src/
│   ├── app/              # Next.js App Router pages
│   │   ├── page.tsx      # Landing page
│   │   ├── layout.tsx    # Root layout
│   │   ├── login/        # Authentication
│   │   ├── register/
│   │   ├── dashboard/    # Main dashboard
│   │   ├── analysis/     # Deep stock analysis
│   │   ├── analytics/    # Advanced charting (14 indicators)
│   │   ├── strategies/   # Strategy explorer & custom strategies
│   │   ├── portfolios/   # Portfolio management
│   │   ├── broker/       # Broker integration & paper trading
│   │   ├── news/         # News & AI signals
│   │   ├── committee/    # AI committee debate panel
│   │   ├── options/      # Options trading
│   │   ├── crypto/       # Cryptocurrency
│   │   ├── tax/          # Tax center
│   │   ├── learn/        # Learning center
│   │   └── admin/        # Admin panel
│   ├── components/       # Reusable UI components
│   ├── lib/              # Fully typed API client (148 functions), utilities, hooks, i18n
│   └── types/            # TypeScript interfaces (130+ types)
│       └── api.ts        # Centralized API response types
├── public/               # Static assets (logos, icons)
├── tailwind.config.ts
└── next.config.js
├── next.config.js
└── package.json
```

## Environment Variables

| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_API_URL` | Backend API URL (e.g., `https://api.strategy-investor.com`) |

## Available Scripts

| Command | Description |
|---------|-------------|
| `npm run dev` | Start development server |
| `npm run build` | Build for production |
| `npm run start` | Start production server (not for static export) |
| `npm run lint` | Run ESLint |
| `npx playwright test` | Run E2E tests (requires Chromium) |
| `npx playwright test --ui` | Run E2E tests with interactive UI |

## Testing

### Unit Tests (Jest)

```bash
npm test              # run all unit tests
npm test -- --watch   # watch mode
```

### E2E Tests (Playwright)

99 end-to-end tests across 8 spec files covering public pages, auth flows,
authenticated pages (27 routes), navigation, user flows, API integration,
critical paths, and smoke tests.

#### Setup (first time)

```bash
# Install browser
npx playwright install chromium

# Create your local credentials file (gitignored)
cp .env.local.example .env.local
# Edit .env.local with your email, password, etc.
```

#### Running

```bash
# Run all E2E tests (reads credentials from .env.local)
npx playwright test

# Run a specific spec file
npx playwright test public-pages.spec.ts

# Run with visible browser
npx playwright test --headed
```

**Environment variables** (set in `frontend/.env.local` or export in shell):

| Variable | Required | Description |
|----------|----------|-------------|
| `E2E_USER_EMAIL` | **Yes** | Login email for authenticated tests |
| `E2E_USER_PASSWORD` | **Yes** | Login password for authenticated tests |
| `E2E_API_URL` | No (default: `http://localhost:8000`) | Backend API for API-level tests |
| `E2E_BASE_URL` | No (default: `http://localhost:3000`) | Frontend URL |
| `E2E_USER_NAME` | No (default: `Ricardo`) | Display name for session injection |
| `E2E_USER_USERNAME` | No (default: `ricardo`) | Username for session injection |

> **Note:** Credentials are never committed. The `.env.local` file is gitignored.
> In CI, credentials are injected via GitHub Actions workflow env vars.

## Contributing

1. Create a feature branch
2. Make your changes
3. Submit a pull request

## License

Proprietary - All rights reserved
