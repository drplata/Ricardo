/**
 * Tests for the Positions page.
 *
 * Covers: rendering, filters, sorting, multi-select, bundle modal,
 * price refresh, empty state, error state, and serialisation display.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mock Phosphor icons ──────────────────────────────────────────────────
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: Record<string, unknown>) => (
          <span data-testid="icon" data-name={String(prop)} {...props} />
        );
      },
    },
  );
});

// ── Mock next/navigation ─────────────────────────────────────────────────
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/positions",
  useSearchParams: () => new URLSearchParams(),
}));

// ── Mock next/link ───────────────────────────────────────────────────────
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: Record<string, unknown>) => (
    <a href={href as string} {...rest}>
      {children as React.ReactNode}
    </a>
  );
});

// ── Mock i18n ────────────────────────────────────────────────────────────
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "positions.title": "Positions",
        "positions.subtitle": "All your positions across every portfolio",
        "positions.total_value": "Total Value",
        "positions.total_cost": "Cost Basis",
        "positions.total_pnl": "Unrealized P&L",
        "positions.no_positions": "No positions yet",
        "positions.no_positions_desc": "Buy your first asset via Trading.",
        "positions.bundle": "Create Portfolio",
        "positions.bundle_desc": "Move selected positions into a new portfolio",
        "positions.bundle_name": "Portfolio Name",
        "positions.bundle_description": "Description (optional)",
        "positions.bundle_success": "Portfolio created with {count} positions",
        "positions.refresh_prices": "Refresh Prices",
        "positions.prices_updated": "Updated {count} positions",
        "positions.all_sources": "All Sources",
        "positions.all_types": "All Types",
        "positions.paper_only": "Paper Only",
        "positions.live_only": "Live Only",
        "positions.source_manual": "Manual",
        "positions.source_strategy": "Strategy",
        "positions.cancel": "Cancel",
        "positions.selected": "{count} selected",
      };
      return map[key] || key;
    },
  }),
}));

// ── Mock lib/utils ───────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
  formatCurrency: (v: number) => `$${Number(v).toFixed(2)}`,
  formatPercent: (v: number) => `${Number(v).toFixed(2)}%`,
}));

// ── Mock layout components ───────────────────────────────────────────────
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-layout">{children}</div>
  ),
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-guard">{children}</div>
  ),
}));
jest.mock("@/components/ui/GlassCard", () => ({
  PageHeader: ({
    title,
    subtitle,
    actions,
  }: {
    title: string;
    subtitle?: string;
    actions?: React.ReactNode;
  }) => (
    <div data-testid="page-header">
      <h1>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
      {actions}
    </div>
  ),
}));
jest.mock("@/components/ui/EmptyState", () => ({
  EmptyState: ({
    title,
    description,
  }: {
    title: string;
    description: string;
  }) => (
    <div data-testid="empty-state">
      <h2>{title}</h2>
      <p>{description}</p>
    </div>
  ),
}));

// ── Mock sonner toast ────────────────────────────────────────────────────
jest.mock("sonner", () => ({
  toast: {
    success: jest.fn(),
    error: jest.fn(),
  },
}));

// ── Mock API ─────────────────────────────────────────────────────────────
const mockList = jest.fn();
const mockBundle = jest.fn();
const mockRefreshPrices = jest.fn();

jest.mock("@/lib/api", () => ({
  useAuthStore: (selector: (s: { token: string }) => string) =>
    selector({ token: "test-token" }),
  positionsApi: {
    list: (...args: unknown[]) => mockList(...args),
    bundle: (...args: unknown[]) => mockBundle(...args),
    refreshPrices: (...args: unknown[]) => mockRefreshPrices(...args),
  },
}));

import PositionsPage from "../page";

// ── Helpers ──────────────────────────────────────────────────────────────

function makePosition(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    portfolio_id: 10,
    ticker: "AAPL",
    company_name: "Apple Inc",
    quantity: 10,
    avg_cost: 150,
    current_price: 175,
    market_value: 1750,
    cost_basis: 1500,
    unrealized_pnl: 250,
    unrealized_pnl_pct: 16.67,
    realized_pnl: 0,
    weight: 50,
    target_weight: null,
    source: "manual",
    side: "long",
    is_paper: true,
    notes: "",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function makeResponse(positions: Record<string, unknown>[] = []) {
  const total_value = positions.reduce(
    (s, p) => s + (p.market_value as number),
    0,
  );
  const total_cost = positions.reduce(
    (s, p) => s + (p.cost_basis as number),
    0,
  );
  return {
    positions,
    count: positions.length,
    total_value,
    total_cost_basis: total_cost,
    total_unrealized_pnl: total_value - total_cost,
    total_unrealized_pnl_pct:
      total_cost > 0 ? ((total_value - total_cost) / total_cost) * 100 : 0,
  };
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <PositionsPage />
    </QueryClientProvider>,
  );
}

// ═══════════════════════════════════════════════════════════════════════════
// TESTS
// ═══════════════════════════════════════════════════════════════════════════

beforeEach(() => {
  jest.clearAllMocks();
});

describe("PositionsPage", () => {
  describe("rendering", () => {
    it("renders page header", async () => {
      mockList.mockResolvedValue(makeResponse());
      renderPage();
      expect(screen.getByText("Positions")).toBeInTheDocument();
    });

    it("renders empty state when no positions", async () => {
      mockList.mockResolvedValue(makeResponse());
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("empty-state")).toBeInTheDocument();
      });
    });

    it("renders positions table with data", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({ id: 1, ticker: "AAPL" }),
          makePosition({
            id: 2,
            ticker: "MSFT",
            company_name: "Microsoft Corp",
            market_value: 3500,
            cost_basis: 3000,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });
      expect(screen.getByText("AAPL")).toBeInTheDocument();
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });

    it("shows summary stat cards with totals", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({
            id: 1,
            market_value: 1750,
            cost_basis: 1500,
            unrealized_pnl: 250,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        // Value appears in both stat card and table cell → use getAllByText
        const matches = screen.getAllByText("$1750.00");
        expect(matches.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("shows Paper/Live badge", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({ id: 1, is_paper: true }),
          makePosition({
            id: 2,
            ticker: "MSFT",
            is_paper: false,
            market_value: 3500,
            cost_basis: 3000,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("Paper")).toBeInTheDocument();
        expect(screen.getByText("Live")).toBeInTheDocument();
      });
    });

    it("shows source badges", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({ id: 1, source: "strategy" }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("strategy")).toBeInTheDocument();
      });
    });
  });

  describe("search", () => {
    it("filters by ticker", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({ id: 1, ticker: "AAPL" }),
          makePosition({
            id: 2,
            ticker: "MSFT",
            market_value: 3500,
            cost_basis: 3000,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      const searchInput = screen.getByTestId("position-search");
      fireEvent.change(searchInput, { target: { value: "msft" } });

      expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });
  });

  describe("multi-select", () => {
    it("shows bundle button when positions selected", async () => {
      mockList.mockResolvedValue(
        makeResponse([makePosition({ id: 1, ticker: "AAPL" })]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      // Initially no bundle button
      expect(screen.queryByTestId("bundle-btn")).not.toBeInTheDocument();

      // Click checkbox on first row
      const row = screen.getByTestId("position-row-AAPL");
      const checkbox = row.querySelector("button");
      if (checkbox) fireEvent.click(checkbox);

      // Bundle button appears
      expect(screen.getByTestId("bundle-btn")).toBeInTheDocument();
    });

    it("select-all toggles all positions", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({ id: 1, ticker: "AAPL" }),
          makePosition({
            id: 2,
            ticker: "MSFT",
            market_value: 3500,
            cost_basis: 3000,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      const selectAll = screen.getByTestId("select-all");
      fireEvent.click(selectAll);

      // Bundle button should show with count 2
      expect(screen.getByTestId("bundle-btn")).toBeInTheDocument();
      expect(screen.getByTestId("bundle-btn").textContent).toContain("2");
    });
  });

  describe("bundle modal", () => {
    it("opens and submits bundle", async () => {
      mockList.mockResolvedValue(
        makeResponse([makePosition({ id: 1, ticker: "AAPL" })]),
      );
      mockBundle.mockResolvedValue({
        portfolio_id: 99,
        portfolio_name: "Tech Bundle",
        positions_moved: 1,
        total_value: 1750,
        message: "Created",
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      // Select a position
      const row = screen.getByTestId("position-row-AAPL");
      const checkbox = row.querySelector("button");
      if (checkbox) fireEvent.click(checkbox);

      // Open modal
      fireEvent.click(screen.getByTestId("bundle-btn"));

      await waitFor(() => {
        expect(screen.getByTestId("bundle-name-input")).toBeInTheDocument();
      });

      // Fill name
      fireEvent.change(screen.getByTestId("bundle-name-input"), {
        target: { value: "Tech Bundle" },
      });

      // Submit
      fireEvent.click(screen.getByTestId("bundle-submit"));

      await waitFor(() => {
        expect(mockBundle).toHaveBeenCalledWith({
          name: "Tech Bundle",
          description: undefined,
          position_ids: [1],
        });
      });
    });

    it("disables submit with empty name", async () => {
      mockList.mockResolvedValue(
        makeResponse([makePosition({ id: 1, ticker: "AAPL" })]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      // Select + open modal
      const row = screen.getByTestId("position-row-AAPL");
      const checkbox = row.querySelector("button");
      if (checkbox) fireEvent.click(checkbox);
      fireEvent.click(screen.getByTestId("bundle-btn"));

      await waitFor(() => {
        expect(screen.getByTestId("bundle-submit")).toBeDisabled();
      });
    });
  });

  describe("price refresh", () => {
    it("calls refresh API", async () => {
      mockList.mockResolvedValue(
        makeResponse([makePosition({ id: 1, ticker: "AAPL" })]),
      );
      mockRefreshPrices.mockResolvedValue({
        updated: 1,
        tickers: ["AAPL"],
        message: "Updated 1 positions",
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("refresh-btn")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByTestId("refresh-btn"));

      await waitFor(() => {
        expect(mockRefreshPrices).toHaveBeenCalled();
      });
    });
  });

  describe("filters", () => {
    it("shows filter panel when toggled", async () => {
      mockList.mockResolvedValue(makeResponse());
      renderPage();

      const filterBtn = screen.getByText("Filters");
      fireEvent.click(filterBtn);

      expect(screen.getByTestId("source-filter")).toBeInTheDocument();
      expect(screen.getByTestId("paper-filter")).toBeInTheDocument();
    });

    it("applies source filter via API", async () => {
      mockList.mockResolvedValue(makeResponse());
      renderPage();

      // Open filters
      fireEvent.click(screen.getByText("Filters"));

      // Select manual source
      const sourceSelect = screen.getByTestId("source-filter");
      fireEvent.change(sourceSelect, { target: { value: "manual" } });

      await waitFor(() => {
        expect(mockList).toHaveBeenCalledWith(
          expect.objectContaining({ source: "manual" }),
        );
      });
    });
  });

  describe("sorting", () => {
    it("sorts by market value descending by default", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({
            id: 1,
            ticker: "AAPL",
            market_value: 1750,
            cost_basis: 1500,
          }),
          makePosition({
            id: 2,
            ticker: "MSFT",
            market_value: 3500,
            cost_basis: 3000,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      // Get the row order — MSFT should be first (higher value)
      const rows = screen.getAllByTestId(/position-row-/);
      expect(rows[0]!.getAttribute("data-testid")).toBe("position-row-MSFT");
    });

    it("toggles sort direction on click", async () => {
      mockList.mockResolvedValue(
        makeResponse([
          makePosition({
            id: 1,
            ticker: "AAPL",
            market_value: 1750,
            cost_basis: 1500,
          }),
          makePosition({
            id: 2,
            ticker: "MSFT",
            market_value: 3500,
            cost_basis: 3000,
          }),
        ]),
      );
      renderPage();
      await waitFor(() => {
        expect(screen.getByTestId("positions-table")).toBeInTheDocument();
      });

      // Click "Market Value" header to toggle to ascending
      const mvHeader = screen.getByText("Market Value");
      fireEvent.click(mvHeader);

      // Now AAPL should be first (ascending)
      const rows = screen.getAllByTestId(/position-row-/);
      expect(rows[0]!.getAttribute("data-testid")).toBe("position-row-AAPL");
    });
  });

  describe("error state", () => {
    it("shows error message on API failure", async () => {
      mockList.mockRejectedValue(new Error("Network error"));
      renderPage();
      await waitFor(() => {
        expect(
          screen.getByText(/Failed to load positions/),
        ).toBeInTheDocument();
      });
    });
  });
});
