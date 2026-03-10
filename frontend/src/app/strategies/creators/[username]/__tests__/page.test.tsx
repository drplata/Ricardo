/**
 * Phase L — Creator Profile Page Tests
 */
import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ───────────────────────────────────────────────────────────────

const mockGetCreatorProfile = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/strategies/creators/alice",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({ username: "alice" }),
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
    getCreatorProfile: (...a: any[]) => mockGetCreatorProfile(...a),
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

import CreatorProfilePage from "../page";

// ── Helpers ─────────────────────────────────────────────────────────────

const PROFILE = {
  username: "alice",
  member_since: "2025-03-01T00:00:00Z",
  strategy_count: 3,
  total_copies: 45,
  total_views: 320,
  avg_rating: 4.3,
  strategies: [
    {
      id: 1,
      name: "Growth Leaders",
      description: "Top growth picks",
      investment_category: "stocks",
      risk_level: 7,
      avg_rating: 4.5,
      rating_count: 12,
      view_count: 150,
      copy_count: 25,
    },
    {
      id: 2,
      name: "Dividend Kings",
      description: "Stable dividends",
      investment_category: "stocks",
      risk_level: 4,
      avg_rating: 4.0,
      rating_count: 8,
      view_count: 100,
      copy_count: 10,
    },
  ],
};

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <CreatorProfilePage />
    </QueryClientProvider>
  );
}

// ── Tests ───────────────────────────────────────────────────────────────

describe("CreatorProfilePage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockGetCreatorProfile.mockResolvedValue(PROFILE);
  });

  it("renders creator username", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("alice")).toBeInTheDocument();
    });
  });

  it("displays strategy count stat", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("3")).toBeInTheDocument();
    });
  });

  it("displays total copies stat", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("45")).toBeInTheDocument();
    });
  });

  it("displays total views stat", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("320")).toBeInTheDocument();
    });
  });

  it("shows published strategies", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Growth Leaders")).toBeInTheDocument();
      expect(screen.getByText("Dividend Kings")).toBeInTheDocument();
    });
  });

  it("shows not found when profile is null", async () => {
    mockGetCreatorProfile.mockResolvedValue(null);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Creator not found")).toBeInTheDocument();
    });
  });

  it("has back to community link", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Back to Community")).toBeInTheDocument();
    });
  });

  it("shows member since date", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/Member since/)).toBeInTheDocument();
    });
  });
});
