/**
 * Tests for the Robo-Advisor Dashboard page (Phase K.7e).
 *
 * Covers: rendering, regime card, allocation charts, rebalance plan,
 * preferences panel, history timeline, analyse button, error/loading states.
 */
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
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

// ── Mock Recharts ────────────────────────────────────────────────────────
jest.mock("recharts", () => ({
  PieChart: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-pie-chart">{children as React.ReactNode}</div>
  ),
  Pie: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-pie">{children as React.ReactNode}</div>
  ),
  Cell: () => <div data-testid="mock-cell" />,
  ResponsiveContainer: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-responsive-container">{children as React.ReactNode}</div>
  ),
  Tooltip: () => null,
  BarChart: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-bar-chart">{children as React.ReactNode}</div>
  ),
  Bar: () => null,
  XAxis: () => null,
  YAxis: () => null,
  CartesianGrid: () => null,
}));

// ── Mock Sonner ──────────────────────────────────────────────────────────
const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

// ── Mock next/navigation ─────────────────────────────────────────────────
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/robo-advisor",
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
        "nav.robo_advisor": "Robo-Advisor",
      };
      return map[key] || key;
    },
  }),
}));

// ── Mock lib/utils ───────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
  safeNum: (v: unknown, fallback = 0): number => {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  },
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

// ── Mock API ─────────────────────────────────────────────────────────────
const mockGetStatus = jest.fn();
const mockAnalyse = jest.fn();
const mockGetHistory = jest.fn();
const mockUpdatePreferences = jest.fn();

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn(
    (selector?: (state: Record<string, unknown>) => unknown) => {
      const state = {
        user: {
          id: 1,
          email: "test@test.com",
          name: "Test User",
          username: "testuser",
          role: "user",
          is_admin: false,
        },
        token: "test-token",
        isAuthenticated: true,
        _hasHydrated: true,
      };
      return selector ? selector(state) : state;
    },
  ),
  roboAdvisorApi: {
    getStatus: (...args: unknown[]) => mockGetStatus(...args),
    analyse: (...args: unknown[]) => mockAnalyse(...args),
    getHistory: (...args: unknown[]) => mockGetHistory(...args),
    updatePreferences: (...args: unknown[]) => mockUpdatePreferences(...args),
    rebalance: jest.fn(),
  },
}));

// ── Helpers ──────────────────────────────────────────────────────────────

import RoboAdvisorRoute from "../page";

function createClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

function renderPage() {
  const client = createClient();
  return render(
    <QueryClientProvider client={client}>
      <RoboAdvisorRoute />
    </QueryClientProvider>,
  );
}

// ── Fixtures ─────────────────────────────────────────────────────────────

const MOCK_PROFILE = {
  id: 1,
  user_id: 1,
  risk_scale: 1.0,
  rebalance_frequency: "monthly",
  drift_threshold: 0.05,
  auto_rebalance: false,
  asset_constraints: null,
  excluded_symbols: null,
  benchmark_symbol: "SPY",
};

const MOCK_SNAPSHOT = {
  id: 42,
  regime: "bull",
  probability: 0.82,
  risk_adjustment: 1.1,
  avg_return: 0.08,
  volatility: 0.15,
  sharpe_ratio: 1.2,
  max_drawdown: 0.10,
  likely_next_regime: "correction",
  transition_probability: 0.3,
  raw_allocation: { equities: 0.6, bonds: 0.3, commodities: 0.1 },
  adjusted_allocation: { equities: 0.55, bonds: 0.35, commodities: 0.1 },
  benchmark_symbol: "SPY",
  detected_at: "2026-02-28T10:00:00Z",
};

const MOCK_STATUS = {
  profile: MOCK_PROFILE,
  latest_snapshot: MOCK_SNAPSHOT,
};

const MOCK_STATUS_NO_SNAPSHOT = {
  profile: MOCK_PROFILE,
  latest_snapshot: null,
};

const MOCK_ANALYSIS = {
  regime: {
    regime: "bear",
    probability: 0.75,
    duration_days: 12,
    avg_return: -0.05,
    volatility: 0.25,
    sharpe_ratio: -0.4,
    max_drawdown: 0.20,
    likely_next_regime: "recovery",
    transition_probability: 0.45,
    risk_adjustment: 0.7,
  },
  allocation: {
    raw: { equities: 0.30, bonds: 0.50, commodities: 0.10, cash: 0.10 },
    adjusted: { equities: 0.25, bonds: 0.55, commodities: 0.10, cash: 0.10 },
  },
  rebalance_plan: {
    should_rebalance: true,
    drift: { equities: -0.10, bonds: 0.08, commodities: 0.02 },
    actions: [
      { asset_class: "equities", direction: "sell", amount: 0.10 },
      { asset_class: "bonds", direction: "buy", amount: 0.08 },
    ],
  },
  snapshot_id: 43,
  profile: MOCK_PROFILE,
};

const MOCK_HISTORY = {
  total: 3,
  limit: 20,
  offset: 0,
  snapshots: [
    { ...MOCK_SNAPSHOT, id: 42, regime: "bull", detected_at: "2026-02-28T10:00:00Z" },
    { ...MOCK_SNAPSHOT, id: 41, regime: "recovery", probability: 0.7, detected_at: "2026-02-25T08:00:00Z" },
    { ...MOCK_SNAPSHOT, id: 40, regime: "bear", probability: 0.65, detected_at: "2026-02-20T14:00:00Z" },
  ],
};

// ── Tests ─────────────────────────────────────────────────────────────────

beforeEach(() => {
  jest.clearAllMocks();
  mockToast.success.mockClear();
  mockToast.error.mockClear();
});

// =============================================================================
// Rendering & Layout
// =============================================================================

describe("Rendering & Layout", () => {
  it("renders inside AuthGuard and AuthenticatedLayout", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("shows page title", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Robo-Advisor")).toBeInTheDocument();
    });
  });

  it("shows subtitle text", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText(/AI-powered adaptive/)).toBeInTheDocument();
    });
  });

  it("shows analyse button", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
  });

  it("shows loading state while fetching", () => {
    mockGetStatus.mockReturnValue(new Promise(() => {})); // Never resolves
    renderPage();
    expect(screen.getByTestId("loading")).toBeInTheDocument();
  });
});

// =============================================================================
// Error States
// =============================================================================

describe("Error States", () => {
  it("shows error state on API failure", async () => {
    mockGetStatus.mockRejectedValue(new Error("Network error"));
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("error-state")).toBeInTheDocument();
    });
  });

  it("shows retry button on error", async () => {
    mockGetStatus.mockRejectedValue(new Error("fail"));
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Retry")).toBeInTheDocument();
    });
  });

  it("retries on retry button click", async () => {
    mockGetStatus
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Retry")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Retry"));
    await waitFor(() => {
      expect(mockGetStatus).toHaveBeenCalledTimes(2);
    });
  });
});

// =============================================================================
// Regime Card
// =============================================================================

describe("Regime Card", () => {
  it("displays regime from latest snapshot", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("regime-card")).toBeInTheDocument();
    });
    expect(screen.getByText("Bull Market")).toBeInTheDocument();
  });

  it("shows confidence percentage", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("82.0% confidence")).toBeInTheDocument();
    });
  });

  it("shows regime statistics", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Avg Return")).toBeInTheDocument();
      expect(screen.getByText("Volatility")).toBeInTheDocument();
      expect(screen.getByText("Sharpe")).toBeInTheDocument();
      expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
    });
  });

  it("shows next regime prediction", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Next Regime")).toBeInTheDocument();
    });
  });

  it("shows no-regime placeholder when no snapshot exists", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS_NO_SNAPSHOT);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("no-regime")).toBeInTheDocument();
    });
    expect(screen.getByText("No regime detected yet")).toBeInTheDocument();
  });
});

// =============================================================================
// Allocation Charts
// =============================================================================

describe("Allocation Charts", () => {
  it("renders allocation charts when snapshot has data", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      const charts = screen.getAllByTestId("allocation-chart");
      expect(charts.length).toBe(2);
    });
  });

  it("shows base and risk-adjusted labels", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Base Allocation")).toBeInTheDocument();
      expect(screen.getByText("Risk-Adjusted")).toBeInTheDocument();
    });
  });

  it("shows allocation legend items", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      // Both charts (base + adjusted) render "equities" and "bonds" legends
      expect(screen.getAllByText(/equities/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/bonds/).length).toBeGreaterThanOrEqual(1);
    });
  });

  it("does not render charts when no snapshot", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS_NO_SNAPSHOT);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("robo-advisor-page")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("allocation-chart")).not.toBeInTheDocument();
  });
});

// =============================================================================
// Profile Summary
// =============================================================================

describe("Profile Summary", () => {
  it("shows profile summary card", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("profile-summary")).toBeInTheDocument();
    });
  });

  it("displays risk scale value", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("1.0×")).toBeInTheDocument();
    });
  });

  it("displays rebalance frequency", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("monthly")).toBeInTheDocument();
    });
  });

  it("displays benchmark symbol", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("SPY")).toBeInTheDocument();
    });
  });
});

// =============================================================================
// Preferences Panel
// =============================================================================

describe("Preferences Panel", () => {
  it("shows collapsed preferences panel", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-panel")).toBeInTheDocument();
    });
    // Should not show sliders when collapsed
    expect(screen.queryByTestId("risk-scale-slider")).not.toBeInTheDocument();
  });

  it("expands preferences on toggle click", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    expect(screen.getByTestId("risk-scale-slider")).toBeInTheDocument();
    expect(screen.getByTestId("frequency-select")).toBeInTheDocument();
    expect(screen.getByTestId("drift-threshold-slider")).toBeInTheDocument();
    expect(screen.getByTestId("auto-rebalance-toggle")).toBeInTheDocument();
    expect(screen.getByTestId("save-preferences-btn")).toBeInTheDocument();
  });

  it("saves preferences on button click", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockUpdatePreferences.mockResolvedValue(MOCK_PROFILE);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    fireEvent.click(screen.getByTestId("save-preferences-btn"));
    await waitFor(() => {
      expect(mockUpdatePreferences).toHaveBeenCalledTimes(1);
    });
  });

  it("shows success toast on preference save", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockUpdatePreferences.mockResolvedValue(MOCK_PROFILE);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    fireEvent.click(screen.getByTestId("save-preferences-btn"));
    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith("Preferences updated");
    });
  });

  it("shows error toast on preference save failure", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockUpdatePreferences.mockRejectedValue(new Error("fail"));
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    fireEvent.click(screen.getByTestId("save-preferences-btn"));
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Failed to save preferences");
    });
  });

  it("changes risk scale via slider", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    const slider = screen.getByTestId("risk-scale-slider");
    fireEvent.change(slider, { target: { value: "1.5" } });
    expect(screen.getByText(/1\.5×/)).toBeInTheDocument();
  });

  it("changes frequency via dropdown", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    const select = screen.getByTestId("frequency-select");
    fireEvent.change(select, { target: { value: "weekly" } });
    expect((select as HTMLSelectElement).value).toBe("weekly");
  });

  it("toggles auto-rebalance checkbox", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("preferences-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("preferences-toggle"));
    const checkbox = screen.getByTestId("auto-rebalance-toggle");
    expect((checkbox as HTMLInputElement).checked).toBe(false);
    fireEvent.click(checkbox);
    expect((checkbox as HTMLInputElement).checked).toBe(true);
  });
});

// =============================================================================
// Analyse Action
// =============================================================================

describe("Analyse Action", () => {
  it("calls analyse API on button click", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue(MOCK_ANALYSIS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(mockAnalyse).toHaveBeenCalledWith({ force_refresh: true });
    });
  });

  it("shows success toast after analysis", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue(MOCK_ANALYSIS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith("Analysis complete — regime detected");
    });
  });

  it("shows error toast on analyse failure", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockRejectedValue(new Error("fail"));
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Analysis failed — please try again");
    });
  });

  it("shows rebalance plan after analysis", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue(MOCK_ANALYSIS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(screen.getByTestId("rebalance-plan")).toBeInTheDocument();
    });
  });

  it("shows rebalance needed badge", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue(MOCK_ANALYSIS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(screen.getByText("Rebalance Needed")).toBeInTheDocument();
    });
  });

  it("shows suggested actions in rebalance plan", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue(MOCK_ANALYSIS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(screen.getByText("SELL")).toBeInTheDocument();
      expect(screen.getByText("BUY")).toBeInTheDocument();
    });
  });
});

// =============================================================================
// Regime History
// =============================================================================

describe("Regime History", () => {
  it("shows history toggle button", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("history-toggle")).toBeInTheDocument();
    });
  });

  it("loads history on toggle click", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockGetHistory.mockResolvedValue(MOCK_HISTORY);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("history-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("history-toggle"));
    await waitFor(() => {
      expect(mockGetHistory).toHaveBeenCalledTimes(1);
    });
  });

  it("shows regime history timeline", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockGetHistory.mockResolvedValue(MOCK_HISTORY);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("history-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("history-toggle"));
    await waitFor(() => {
      expect(screen.getByTestId("regime-history")).toBeInTheDocument();
    });
  });

  it("shows multiple snapshots in history", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockGetHistory.mockResolvedValue(MOCK_HISTORY);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("history-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("history-toggle"));
    await waitFor(() => {
      expect(screen.getByTestId("regime-history")).toBeInTheDocument();
    });
    // "Bull Market" appears in both the main RegimeCard AND history — use scoped query
    const timeline = screen.getByTestId("regime-history");
    expect(within(timeline).getByText("Recovery")).toBeInTheDocument();
    expect(within(timeline).getByText("Bear Market")).toBeInTheDocument();
  });

  it("shows empty state when no history", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockGetHistory.mockResolvedValue({ total: 0, limit: 20, offset: 0, snapshots: [] });
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("history-toggle")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("history-toggle"));
    await waitFor(() => {
      expect(screen.getByText(/No regime history/)).toBeInTheDocument();
    });
  });
});

// =============================================================================
// Edge Cases
// =============================================================================

describe("Edge Cases", () => {
  it("handles null allocation in snapshot gracefully", async () => {
    const statusWithNullAlloc = {
      profile: MOCK_PROFILE,
      latest_snapshot: {
        ...MOCK_SNAPSHOT,
        raw_allocation: null,
        adjusted_allocation: null,
      },
    };
    mockGetStatus.mockResolvedValue(statusWithNullAlloc);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("regime-card")).toBeInTheDocument();
    });
    // Should show "No allocation data" text inside the charts
    const noDataTexts = screen.getAllByText("No allocation data");
    expect(noDataTexts.length).toBeGreaterThanOrEqual(1);
  });

  it("handles analysis with no rebalance plan", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue({
      ...MOCK_ANALYSIS,
      rebalance_plan: null,
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(mockAnalyse).toHaveBeenCalled();
    });
    expect(screen.queryByTestId("rebalance-plan")).not.toBeInTheDocument();
  });

  it("handles rebalance plan with on-target status", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    mockAnalyse.mockResolvedValue({
      ...MOCK_ANALYSIS,
      rebalance_plan: {
        should_rebalance: false,
        drift: {},
        actions: [],
      },
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("analyse-btn")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByTestId("analyse-btn"));
    await waitFor(() => {
      expect(screen.getByText("On Target")).toBeInTheDocument();
    });
  });

  it("renders the page data-testid correctly", async () => {
    mockGetStatus.mockResolvedValue(MOCK_STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("robo-advisor-page")).toBeInTheDocument();
    });
  });
});
