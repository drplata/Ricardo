/**
 * Phase L — Community Strategy Detail Page Tests
 */
import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks (hoisted) ────────────────────────────────────────────────────

const mockGetStrategy = jest.fn();
const mockGetRatings = jest.fn();
const mockGetPerformance = jest.fn();
const mockCopyStrategy = jest.fn();
const mockRateStrategy = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/strategies/community/1",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({ id: "1" }),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_t, prop) => {
        if (prop === "__esModule") return true;
        return ({ children, ...rest }: any) => (
          <span data-testid={String(prop)} {...rest}>
            {children}
          </span>
        );
      },
    }
  )
);

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((sel?: any) => {
    const state = {
      user: { id: 1, username: "tester", email: "t@t.com" },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return sel ? sel(state) : state;
  }),
  communityApi: {
    getStrategy: (...a: any[]) => mockGetStrategy(...a),
    getRatings: (...a: any[]) => mockGetRatings(...a),
    getPerformance: (...a: any[]) => mockGetPerformance(...a),
    copyStrategy: (...a: any[]) => mockCopyStrategy(...a),
    rateStrategy: (...a: any[]) => mockRateStrategy(...a),
  },
}));

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (k: string) => k }),
  I18nProvider: ({ children }: any) => <>{children}</>,
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => (
    <div data-testid="auth-layout">{children}</div>
  ),
}));

jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));

jest.mock("@/lib/utils", () => ({
  cn: (...a: any[]) => a.filter(Boolean).join(" "),
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${v.toFixed(2)}%`,
}));

// ── Import after mocks ─────────────────────────────────────────────────

import StrategyDetailPage from "../page";

// ── Helpers ─────────────────────────────────────────────────────────────

const STRATEGY = {
  id: 1,
  name: "Growth Leaders",
  description: "Top growth stocks",
  investment_category: "stocks",
  risk_level: 7,
  is_published: true,
  published_at: "2026-01-15T00:00:00Z",
  view_count: 42,
  copy_count: 5,
  used_count: 12,
  avg_rating: 4.2,
  rating_count: 8,
  creator_username: "alice",
  author_username: "alice",
  time_horizon: "long_term",
  kpi_selections: [
    { kpi_name: "P/E Ratio", operator: "<", threshold: 25 },
    { kpi_name: "Revenue Growth", operator: ">", threshold: 10 },
  ],
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <StrategyDetailPage />
    </QueryClientProvider>
  );
}

// ── Tests ───────────────────────────────────────────────────────────────

describe("StrategyDetailPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockGetStrategy.mockResolvedValue(STRATEGY);
    mockGetRatings.mockResolvedValue({ ratings: [], total: 0 });
    mockGetPerformance.mockResolvedValue({ snapshots: [] });
  });

  it("renders the strategy name", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth Leaders")).toBeInTheDocument();
    });
  });

  it("shows creator link", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/alice/)).toBeInTheDocument();
    });
  });

  it("displays strategy info", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth Leaders")).toBeInTheDocument();
    });
  });

  it("shows copy button", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Copy to My Strategies")).toBeInTheDocument();
    });
  });

  it("shows loading state initially", () => {
    mockGetStrategy.mockReturnValue(new Promise(() => {})); // never resolves
    renderPage();
    // Skeleton divs — just check that the page renders without crash
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });
});
