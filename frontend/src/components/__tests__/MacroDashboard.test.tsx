/**
 * Tests for MacroDashboard — Phase 4a international + regime tabs.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import MacroDashboard from "../MacroDashboard";

// ── API mock ─────────────────────────────────────────────────────────

jest.mock("@/lib/api", () => ({
  macroApi: {
    dashboard: jest.fn().mockResolvedValue({
      indicators: {
        FEDFUNDS: { name: "Fed Funds Rate", value: 4.5, date: "2026-01-15" },
        DGS10: { name: "10Y Treasury", value: 4.2, date: "2026-01-15" },
      },
      signals: { FEDFUNDS: "neutral", DGS10: "bullish" },
      recession_probability: 22,
    }),
    international: jest.fn().mockResolvedValue({
      region: "eurozone",
      indicators: {
        ecb_rate: {
          name: "ECB Main Refinancing Rate",
          current: 4.25,
          prev_month: 4.25,
          prev_year: 3.75,
          unit: "%",
          frequency: "monthly",
          last_date: "2026-02-01",
        },
      },
      signals: [],
      last_updated: "2026-03-01T12:00:00Z",
    }),
    regime: jest.fn().mockResolvedValue({
      regime: "neutral",
      signals: [
        { indicator: "VIX", signal: "Calm", detail: "VIX = 18.2" },
        { indicator: "Yield Curve", signal: "Normal", detail: "Spread = 0.50%" },
      ],
      snapshot: { vix: 18.2, yield_spread: 0.5, inflation: 2.8 },
      last_updated: "2026-03-01T12:30:00Z",
    }),
  },
}));

// ── Phosphor icons mock ─────────────────────────────────────────────

jest.mock("@phosphor-icons/react", () => ({
  Globe: (props: Record<string, unknown>) => <span data-testid="icon-globe" {...props} />,
  GlobeHemisphereWest: (props: Record<string, unknown>) => <span data-testid="icon-intl" {...props} />,
  TrendUp: (props: Record<string, unknown>) => <span data-testid="icon-up" {...props} />,
  TrendDown: (props: Record<string, unknown>) => <span data-testid="icon-down" {...props} />,
  Minus: (props: Record<string, unknown>) => <span data-testid="icon-minus" {...props} />,
  Warning: (props: Record<string, unknown>) => <span data-testid="icon-warning" {...props} />,
  Lightning: (props: Record<string, unknown>) => <span data-testid="icon-lightning" {...props} />,
}));

// ── Helpers ──────────────────────────────────────────────────────────

function wrapper({ children }: { children: React.ReactNode }) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

function renderDashboard() {
  return render(<MacroDashboard />, { wrapper });
}

// ── Tab rendering ───────────────────────────────────────────────────

describe("MacroDashboard tabs", () => {
  it("renders 3 tab buttons", () => {
    renderDashboard();
    expect(screen.getByTestId("macro-tabs")).toBeInTheDocument();
    expect(screen.getByTestId("tab-us")).toBeInTheDocument();
    expect(screen.getByTestId("tab-international")).toBeInTheDocument();
    expect(screen.getByTestId("tab-regime")).toBeInTheDocument();
  });

  it("defaults to US tab", () => {
    renderDashboard();
    expect(screen.getByTestId("tab-us")).toHaveClass("border-primary");
  });

  it("switches to international tab on click", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-international"));
    await waitFor(() => {
      expect(screen.getByTestId("region-selector")).toBeInTheDocument();
    });
  });

  it("switches to regime tab on click", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-regime"));
    await waitFor(() => {
      expect(screen.getByTestId("regime-panel")).toBeInTheDocument();
    });
  });
});

// ── US tab ──────────────────────────────────────────────────────────

describe("US Economy tab", () => {
  it("shows indicators when data loads", async () => {
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText("Fed Funds Rate")).toBeInTheDocument();
    });
  });

  it("shows recession probability gauge", async () => {
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText("Recession Probability")).toBeInTheDocument();
      expect(screen.getByText("22%")).toBeInTheDocument();
    });
  });
});

// ── International tab ───────────────────────────────────────────────

describe("International tab", () => {
  it("shows region selector with 5 options", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-international"));
    await waitFor(() => {
      expect(screen.getByTestId("region-eurozone")).toBeInTheDocument();
      expect(screen.getByTestId("region-uk")).toBeInTheDocument();
      expect(screen.getByTestId("region-japan")).toBeInTheDocument();
      expect(screen.getByTestId("region-china")).toBeInTheDocument();
      expect(screen.getByTestId("region-global")).toBeInTheDocument();
    });
  });

  it("shows international indicator data", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-international"));
    await waitFor(() => {
      expect(screen.getByTestId("intl-panel")).toBeInTheDocument();
      expect(screen.getByText("ECB Main Refinancing Rate")).toBeInTheDocument();
    });
  });

  it("changes region on button click", async () => {
    const { macroApi } = require("@/lib/api");
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-international"));
    await waitFor(() => screen.getByTestId("region-uk"));

    fireEvent.click(screen.getByTestId("region-uk"));
    await waitFor(() => {
      expect(macroApi.international).toHaveBeenCalledWith("uk");
    });
  });

  it("shows updated date", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-international"));
    await waitFor(() => {
      expect(screen.getByText(/Updated/)).toBeInTheDocument();
    });
  });
});

// ── Regime tab ──────────────────────────────────────────────────────

describe("Regime tab", () => {
  it("shows regime badge", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-regime"));
    await waitFor(() => {
      expect(screen.getByTestId("regime-panel")).toBeInTheDocument();
      expect(screen.getByText("Neutral")).toBeInTheDocument();
    });
  });

  it("shows signal breakdown", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-regime"));
    await waitFor(() => {
      expect(screen.getByText("VIX")).toBeInTheDocument();
      expect(screen.getByText("Calm")).toBeInTheDocument();
      expect(screen.getByText("Yield Curve")).toBeInTheDocument();
    });
  });

  it("shows snapshot values", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-regime"));
    await waitFor(() => {
      expect(screen.getByText("18.20")).toBeInTheDocument();
    });
  });

  it("displays current macro regime label", async () => {
    renderDashboard();
    fireEvent.click(screen.getByTestId("tab-regime"));
    await waitFor(() => {
      expect(screen.getByText("Current Macro Regime")).toBeInTheDocument();
    });
  });
});

// ── Edge cases ──────────────────────────────────────────────────────

describe("Edge cases", () => {
  it("renders without ticker prop", () => {
    renderDashboard();
    expect(screen.getByText("Economic Context")).toBeInTheDocument();
  });

  it("renders with ticker prop", () => {
    render(<MacroDashboard ticker="AAPL" />, { wrapper });
    expect(screen.getByText("Economic Context")).toBeInTheDocument();
  });
});
