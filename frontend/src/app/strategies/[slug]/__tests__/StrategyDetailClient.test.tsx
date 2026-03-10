/**
 * Tests for StrategyDetailClient component.
 * Covers: loading/error states, strategy details rendering, key metrics,
 *         risk badge, fork button visibility, fork flow (success/error).
 */
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = (p: Record<string, unknown>) => (
          <span data-testid="icon" data-name={name} {...p} />
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

// Mock next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
}));

// Mock BacktestWidget
jest.mock("@/components/BacktestWidget", () => ({
  __esModule: true,
  default: () => <div data-testid="backtest-widget">BacktestWidget</div>,
}));

// Mock sonner
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
jest.mock("sonner", () => ({
  toast: { success: mockToastSuccess, error: mockToastError },
}));

// Mock auth store + customStrategyApi
const mockForkStrategy = jest.fn();

const mockAuthState: Record<string, any> = {
  user: { id: 1, email: "t@t.com" },
  isAuthenticated: true,
  token: "tok",
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    return selector ? selector(mockAuthState) : mockAuthState;
  }),
  customStrategyApi: {
    forkStrategy: (...args: any[]) => mockForkStrategy(...args),
  },
}));

import StrategyDetailClient from "@/app/strategies/[slug]/StrategyDetailClient";

// Spy on global fetch
const mockFetch = jest.fn();
global.fetch = mockFetch;

const STRATEGY_RESPONSE = {
  strategy_id: 1,
  name: "Value Investing",
  slug: "value-investing",
  category: "fundamental",
  description: "A strategy focused on undervalued stocks",
  risk_level: "moderate",
  time_horizon: "long_term",
  best_market_condition: "bull",
  expected_annual_return: 0.12,
  expected_volatility: 0.15,
  expected_sharpe_ratio: 1.2,
  expected_max_drawdown: -0.2,
  minimum_capital: 5000,
  suitable_for_beginners: true,
  requires_active_management: false,
  is_active: true,
};

function mockFetchSuccess() {
  mockFetch
    .mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve(STRATEGY_RESPONSE),
    })
    .mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ aligned_stocks: [] }),
    })
    .mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve([]),
    });
}

describe("StrategyDetailClient", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockFetch.mockReset();
    mockAuthState.isAuthenticated = true;
  });

  /* ──────────────────── Loading & Error States ──────────────────── */

  it("shows loading state initially", () => {
    mockFetch.mockReturnValue(new Promise(() => {}));
    render(<StrategyDetailClient slug="value-investing" />);
    const pulseElements = document.querySelectorAll(".shimmer");
    expect(pulseElements.length).toBeGreaterThan(0);
  });

  it("renders strategy details after fetch", async () => {
    mockFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);

    const matches = await screen.findAllByText("Value Investing");
    expect(matches.length).toBeGreaterThanOrEqual(1);
    const descMatches = screen.getAllByText(
      "A strategy focused on undervalued stocks",
    );
    expect(descMatches.length).toBeGreaterThanOrEqual(1);
  });

  it("shows error state on fetch failure", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 404,
    });

    render(<StrategyDetailClient slug="nonexistent" />);

    expect(
      await screen.findByText("Strategy Not Found"),
    ).toBeInTheDocument();
  });

  it("renders key metrics after loading", async () => {
    mockFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);

    expect(await screen.findByText("Key Metrics")).toBeInTheDocument();
    expect(screen.getByText("Expected Annual Return")).toBeInTheDocument();
    expect(screen.getByText("Expected Volatility")).toBeInTheDocument();
    expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
    expect(screen.getByText("Sharpe Ratio")).toBeInTheDocument();
  });

  it("renders the risk badge", async () => {
    mockFetchSuccess();
    render(<StrategyDetailClient slug="value-investing" />);

    expect(await screen.findByText("Moderate Risk")).toBeInTheDocument();
  });

  /* ──────────────────── Fork Strategy ──────────────────── */

  describe("Fork Strategy", () => {
    it("renders fork button when authenticated", async () => {
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      expect(screen.getByTestId("fork-strategy-btn")).toBeInTheDocument();
      expect(screen.getByText("Fork Strategy")).toBeInTheDocument();
    });

    it("hides fork button when not authenticated", async () => {
      mockAuthState.isAuthenticated = false;
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      expect(screen.queryByTestId("fork-strategy-btn")).not.toBeInTheDocument();
    });

    it("calls forkStrategy API with slug when clicked", async () => {
      mockForkStrategy.mockResolvedValue({
        message: "Forked",
        source_name: "Value Investing",
        kpis_copied: 3,
        strategy: { id: 99, slug: "value-investing-fork" },
      });
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      fireEvent.click(screen.getByTestId("fork-strategy-btn"));
      await waitFor(() => {
        expect(mockForkStrategy).toHaveBeenCalledWith("value-investing");
      });
    });

    it("shows success toast and navigates on successful fork", async () => {
      mockForkStrategy.mockResolvedValue({
        message: "Forked",
        source_name: "Value Investing",
        kpis_copied: 3,
        strategy: { id: 99, slug: "value-investing-fork" },
      });
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      fireEvent.click(screen.getByTestId("fork-strategy-btn"));
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith(
          'Forked "Value Investing" as your custom strategy!'
        );
        expect(mockPush).toHaveBeenCalledWith("/strategies/create");
      });
    });

    it("shows error toast with detail on fork failure", async () => {
      mockForkStrategy.mockRejectedValue({
        response: { data: { detail: "Strategy not found" } },
      });
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      fireEvent.click(screen.getByTestId("fork-strategy-btn"));
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("Strategy not found");
      });
    });

    it("shows generic error toast when no detail", async () => {
      mockForkStrategy.mockRejectedValue({ message: "Network error" });
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      fireEvent.click(screen.getByTestId("fork-strategy-btn"));
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("Failed to fork strategy");
      });
    });

    it("shows 'Forking...' text while fork is in progress", async () => {
      mockForkStrategy.mockReturnValue(new Promise(() => {}));
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      fireEvent.click(screen.getByTestId("fork-strategy-btn"));
      await waitFor(() => {
        expect(screen.getByText("Forking...")).toBeInTheDocument();
      });
    });

    it("disables fork button while forking", async () => {
      mockForkStrategy.mockReturnValue(new Promise(() => {}));
      mockFetchSuccess();
      render(<StrategyDetailClient slug="value-investing" />);
      await screen.findAllByText("Value Investing");
      fireEvent.click(screen.getByTestId("fork-strategy-btn"));
      await waitFor(() => {
        expect(screen.getByTestId("fork-strategy-btn")).toBeDisabled();
      });
    });
  });
});
