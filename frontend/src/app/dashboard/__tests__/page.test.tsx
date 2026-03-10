/**
 * Tests for the Dashboard page.
 */
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Mock Phosphor icons
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: any) => <span data-testid="icon" data-name={String(prop)} {...props} />;
      },
    }
  );
});

// Mock framer-motion (avoids animation complexity in tests)
jest.mock("framer-motion", () => ({
  motion: new Proxy(
    {},
    {
      get: (_target, prop) => {
        return ({ children, ...rest }: any) => {
          const Tag = typeof prop === "string" ? prop : "div";
          return <Tag {...rest}>{children}</Tag>;
        };
      },
    }
  ),
  AnimatePresence: ({ children }: any) => <>{children}</>,
  useInView: () => true,
}));

// Mock next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// Mock next/navigation
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/dashboard",
  useSearchParams: () => new URLSearchParams(),
}));

// Mock i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "dashboard.title": "Dashboard",
      };
      return map[key] || key;
    },
  }),
}));

// Mock API & auth store
jest.mock("@/lib/api", () => ({
  portfolioApi: { list: jest.fn().mockResolvedValue({ portfolios: [] }) },
  marketApi: {
    marketOverview: jest.fn().mockResolvedValue({
      indices: {
        SPY: { price: 5100.25, change_percent: 0.52 },
        QQQ: { price: 450.10, change_percent: -0.15 },
        VIX: { price: 18.3, change_percent: -2.1 },
      },
      sectors: {
        Technology: { change_percent: 1.2 },
        Healthcare: { change_percent: -0.5 },
      },
      market_status: "closed",
    }),
    news: jest.fn().mockResolvedValue({
      news: [
        { title: "Test News Article", source: "Reuters", url: "https://example.com" },
      ],
    }),
    spyChart: jest.fn().mockResolvedValue({ data: [{ date: "2026-01-01", value: 5000 }] }),
  },
  strategyApi: {
    list: jest.fn().mockResolvedValue({
      strategies: [
        { id: 1, name: "Growth Strategy", slug: "growth", category: "growth", risk_level: "moderate", expected_annual_return: 0.12 },
      ],
    }),
  },
  marketMoversApi: {
    all: jest.fn().mockResolvedValue({
      gainers: [
        { symbol: "AAPL", name: "Apple Inc", price: 185.5, changesPercentage: 3.2 },
        { symbol: "MSFT", name: "Microsoft", price: 420.1, changesPercentage: 2.8 },
      ],
      losers: [
        { symbol: "TSLA", name: "Tesla Inc", price: 210.3, changesPercentage: -4.1 },
      ],
      actives: [],
    }),
  },
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "test@test.com", name: "Test User", username: "testuser", role: "user", is_admin: false },
      token: "test-token",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
}));

// Mock lib/utils
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${v.toFixed(2)}%`,
  getValueColor: () => "text-green-500",
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// Mock CurrencyContext so useCurrency doesn't need a real provider
jest.mock("@/contexts/CurrencyContext", () => ({
  useCurrency: () => ({
    currency: "USD",
    setCurrency: jest.fn(),
    locale: "en-US",
    rate: 1,
    loading: false,
    formatMoney: (v: number) => `$${Number(v || 0).toFixed(2)}`,
    formatLarge: (v: number) => `$${Number(v || 0).toFixed(2)}`,
    convert: (v: number) => Number(v || 0),
  }),
  CurrencyProvider: ({ children }: any) => children,
}));

// Mock components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/Charts", () => ({
  SPYChart: () => <div data-testid="spy-chart" />,
  SectorBarChart: () => <div data-testid="sector-chart" />,
}));
jest.mock("@/components/DashboardSidebar", () => ({
  DashboardSidebar: () => <div data-testid="sidebar" />,
  MobileHeader: () => <div data-testid="mobile-header" />,
}));
jest.mock("@/components/Onboarding", () => ({
  WelcomeModal: () => null,
  OnboardingChecklist: () => <div data-testid="onboarding" />,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));
jest.mock("@/components/AIProfessorFAB", () => ({
  AIProfessorFAB: () => null,
}));
jest.mock("@/components/ui/Skeleton", () => ({
  StatSkeleton: () => <div data-testid="stat-skeleton" />,
  NewsItemSkeleton: () => <div data-testid="news-skeleton" />,
}));
jest.mock("@/components/ui/PageTransition", () => ({
  PageTransition: ({ children }: any) => <div>{children}</div>,
  StaggerContainer: ({ children, className }: any) => <div className={className}>{children}</div>,
  StaggerItem: ({ children, className }: any) => <div className={className}>{children}</div>,
}));

import DashboardPage from "../page";

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
  );
}

describe("DashboardPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders without crashing", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });

  it("displays welcome message with user name", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText(/Welcome, Test/)).toBeInTheDocument();
  });

  it("has a New Portfolio button linking to /portfolios/new", () => {
    renderWithProviders(<DashboardPage />);
    const btn = screen.getByText("New Portfolio");
    expect(btn).toBeInTheDocument();
    expect(btn.closest("a")).toHaveAttribute("href", "/portfolios/new");
  });

  it("renders stat cards with labels", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Total Value")).toBeInTheDocument();
    expect(screen.getByText("Portfolios")).toBeInTheDocument();
    expect(screen.getByText("S&P 500")).toBeInTheDocument();
  });

  it("renders the VIX stat card", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText(/VIX/)).toBeInTheDocument();
  });

  it("renders Your Portfolios section", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Your Portfolios")).toBeInTheDocument();
  });

  it("renders Quick Actions section with links", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Quick Actions")).toBeInTheDocument();
    expect(screen.getByText("Options")).toBeInTheDocument();
    expect(screen.getByText("Crypto")).toBeInTheDocument();
    expect(screen.getByText("Tax-Loss Harvesting")).toBeInTheDocument();
  });

  it("renders Market News section", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Market News")).toBeInTheDocument();
  });

  it("renders Top Movers section", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Top Movers")).toBeInTheDocument();
    expect(screen.getByText("Gainers")).toBeInTheDocument();
    expect(screen.getByText("Losers")).toBeInTheDocument();
  });

  it("renders Strategies section", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Strategies")).toBeInTheDocument();
  });

  it("renders market status banner", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText(/Market\s+(Open|Closed)/)).toBeInTheDocument();
  });

  it("has clickable Market Indices heading with View All link", () => {
    renderWithProviders(<DashboardPage />);
    const viewAllLinks = screen.getAllByText("View All");
    expect(viewAllLinks.length).toBeGreaterThanOrEqual(1);
  });

  it("renders the S&P 500 Performance chart section", async () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("S&P 500 Performance")).toBeInTheDocument();
    // SPYChart renders after async query resolves
    const chart = await screen.findByTestId("spy-chart");
    expect(chart).toBeInTheDocument();
  });

  it("renders the Sectors section", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByText("Sectors")).toBeInTheDocument();
  });

  it("wraps content in AuthGuard", () => {
    renderWithProviders(<DashboardPage />);
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
  });
});
