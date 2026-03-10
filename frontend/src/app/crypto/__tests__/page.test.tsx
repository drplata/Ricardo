/**
 * Tests for the Crypto page.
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
  usePathname: () => "/crypto",
  useSearchParams: () => new URLSearchParams(),
}));

// Mock i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "crypto.title": "Crypto",
      };
      return map[key] || key;
    },
  }),
}));

// Mock API
jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "test@test.com", name: "Test User", username: "testuser", role: "user", is_admin: false },
      token: "test-token",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
  cryptoApi: {
    marketOverview: jest.fn().mockResolvedValue({
      total_market_cap: 2500000000000,
      total_volume_24h: 100000000000,
      btc_dominance: 52.3,
      eth_dominance: 16.1,
      top_gainers: [],
      top_losers: [],
    }),
    top: jest.fn().mockResolvedValue({ assets: [] }),
    categories: jest.fn().mockResolvedValue({ categories: [] }),
  },
}));

// Mock lib/utils
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${v.toFixed(2)}%`,
  getValueColor: () => "text-green-500",
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
  formatLargeNumber: (v: number) => `$${(v / 1e12).toFixed(2)}T`,
}));

// Mock components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

import CryptoPage from "../page";

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
  );
}

describe("CryptoPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders without crashing", () => {
    renderWithProviders(<CryptoPage />);
    // PageHeader h1 + breadcrumb h1 both render "Crypto"
    expect(screen.getAllByText("Crypto").length).toBeGreaterThanOrEqual(1);
  });

  it("renders market overview stat cards", () => {
    renderWithProviders(<CryptoPage />);
    expect(screen.getByText("Total Market Cap")).toBeInTheDocument();
    expect(screen.getByText("24h Volume")).toBeInTheDocument();
    expect(screen.getByText("BTC Dominance")).toBeInTheDocument();
    expect(screen.getByText("ETH Dominance")).toBeInTheDocument();
  });

  it("renders search input", () => {
    renderWithProviders(<CryptoPage />);
    expect(screen.getByPlaceholderText("Search cryptocurrencies...")).toBeInTheDocument();
  });

  it("renders category filter", () => {
    renderWithProviders(<CryptoPage />);
    expect(screen.getByLabelText("Filter by category")).toBeInTheDocument();
  });

  it("renders the assets table headers", () => {
    renderWithProviders(<CryptoPage />);
    expect(screen.getByText("Name")).toBeInTheDocument();
    expect(screen.getByText("Price")).toBeInTheDocument();
    expect(screen.getByText("Market Cap")).toBeInTheDocument();
  });
});
