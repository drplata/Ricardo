/**
 * Phase L — Leaderboard Page Tests
 */
import React from "react";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ───────────────────────────────────────────────────────────────

const mockGetLeaderboard = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/strategies/leaderboard",
  useSearchParams: () => new URLSearchParams(),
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
    getLeaderboard: (...a: any[]) => mockGetLeaderboard(...a),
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

jest.mock("@/lib/utils", () => ({
  cn: (...a: any[]) => a.filter(Boolean).join(" "),
}));

// ── Import ──────────────────────────────────────────────────────────────

import LeaderboardPage from "../../leaderboard/page";

// ── Helpers ─────────────────────────────────────────────────────────────

const ENTRIES = [
  {
    id: 1,
    name: "Alpha Growth",
    investment_category: "stocks",
    risk_level: 7,
    avg_rating: 4.5,
    copy_count: 20,
    view_count: 100,
    rank: 1,
    return_pct: 32.5,
    sharpe_ratio: 1.8,
    max_drawdown_pct: -8.2,
    author_username: "alice",
  },
  {
    id: 2,
    name: "Steady Income",
    investment_category: "bonds",
    risk_level: 3,
    avg_rating: 3.9,
    copy_count: 10,
    view_count: 50,
    rank: 2,
    return_pct: 12.1,
    sharpe_ratio: 2.1,
    max_drawdown_pct: -3.0,
    author_username: "bob",
  },
];

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <LeaderboardPage />
    </QueryClientProvider>
  );
}

// ── Tests ───────────────────────────────────────────────────────────────

describe("LeaderboardPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockGetLeaderboard.mockResolvedValue({ leaderboard: ENTRIES });
  });

  it("renders page title", async () => {
    renderPage();
    expect(screen.getByText("leaderboard.title")).toBeInTheDocument();
  });

  it("shows leaderboard entries", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Alpha Growth")).toBeInTheDocument();
      expect(screen.getByText("Steady Income")).toBeInTheDocument();
    });
  });

  it("displays return percentages", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("+32.50%")).toBeInTheDocument();
      expect(screen.getByText("+12.10%")).toBeInTheDocument();
    });
  });

  it("shows creator names", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("alice")).toBeInTheDocument();
      expect(screen.getByText("bob")).toBeInTheDocument();
    });
  });

  it("displays empty state when no entries", async () => {
    mockGetLeaderboard.mockResolvedValue({ leaderboard: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("No strategies found")).toBeInTheDocument();
    });
  });

  it("has sort filter buttons", () => {
    renderPage();
    expect(screen.getByText("Highest Returns")).toBeInTheDocument();
    expect(screen.getByText("Best Risk-Adjusted")).toBeInTheDocument();
    expect(screen.getByText("Most Copied")).toBeInTheDocument();
    expect(screen.getByText("Most Viewed")).toBeInTheDocument();
  });

  it("has period filter buttons", () => {
    renderPage();
    expect(screen.getByText("1 Month")).toBeInTheDocument();
    expect(screen.getByText("All Time")).toBeInTheDocument();
  });

  it("renders back link to community", () => {
    renderPage();
    expect(screen.getByText("community.back")).toBeInTheDocument();
  });
});
