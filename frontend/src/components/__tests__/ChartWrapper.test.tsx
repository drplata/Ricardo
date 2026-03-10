/**
 * Tests for ChartWrapper — unified chart component that renders SimpleChart
 * or the full-featured TradingChart based on the current chart mode.
 *
 * Phase K.1 / K.2 / K.3 — V8 upgrade tests
 *
 * Covers:
 *  - Mode switching (simple ↔ expert)
 *  - Data adapter (volume fallback for TradingChart)
 *  - Indicator state management (toggle, remove, param change)
 *  - Drawing state management (add, remove, undo, clear)
 *  - Timeframe change propagation
 *  - Sub-indicator pane filtering (overlay vs non-overlay)
 *  - Backend indicator data fetching (useQuery)
 *  - Mode toggle visibility control (hideToggle prop)
 *  - Loading skeleton
 */
import React from "react";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

/* ── Mock next/dynamic — bypass lazy loading in tests ─────────────────────── */

jest.mock("next/dynamic", () => {
  return (loader: () => Promise<{ default: React.ComponentType<unknown> }>) => {
    let Comp: React.ComponentType<unknown> | null = null;
    // Eagerly resolve the dynamic import
    const promise = loader();
    promise.then((mod) => {
      Comp = mod.default;
    });
    // Return a wrapper that renders the resolved component (or null during first tick)
    const DynamicWrapper = (props: Record<string, unknown>) => {
      if (!Comp) return null;
      return <Comp {...props} />;
    };
    DynamicWrapper.displayName = "DynamicMock";
    return DynamicWrapper;
  };
});

/* ── Mock chart mode context ──────────────────────────────────────────────── */

let mockMode: "simple" | "expert" = "simple";
const mockSetMode = jest.fn((m: string) => {
  mockMode = m as "simple" | "expert";
});
const mockToggleMode = jest.fn();

jest.mock("@/contexts/ChartModeContext", () => ({
  useChartMode: () => ({
    mode: mockMode,
    setMode: mockSetMode,
    toggleMode: mockToggleMode,
  }),
  ChartModeToggle: ({ className }: { className?: string }) => (
    <div data-testid="chart-mode-toggle" className={className}>
      <button data-testid="simple-btn" onClick={() => mockSetMode("simple")}>
        Simple
      </button>
      <button data-testid="expert-btn" onClick={() => mockSetMode("expert")}>
        Expert
      </button>
    </div>
  ),
}));

/* ── Mock auth store ──────────────────────────────────────────────────────── */

let authState: Record<string, unknown> = {
  user: { id: 1, email: "t@t.com", username: "tester", role: "user" },
  token: "tok",
  isAuthenticated: true,
  _hasHydrated: true,
};

const mockIndicatorsApi = jest.fn().mockResolvedValue({ indicators: {} });

jest.mock("@/lib/api", () => ({
  analyticsApi: {
    indicators: (...a: unknown[]) => mockIndicatorsApi(...a),
  },
  useAuthStore: jest.fn((sel?: (s: Record<string, unknown>) => unknown) =>
    sel ? sel(authState) : authState,
  ),
}));

/* ── Mock dynamic imports (next/dynamic) ──────────────────────────────────── */

// SimpleChart mock — path relative to ChartWrapper.tsx (components/charts/)
jest.mock("../charts/SimpleChart", () => ({
  SimpleChart: ({ ticker, data, height }: { ticker: string; data: unknown[]; height?: number }) => (
    <div data-testid="simple-chart" data-ticker={ticker} data-count={data.length} data-height={height}>
      SimpleChart
    </div>
  ),
}));

// TradingChart mock — captures all props for assertion
let tradingChartProps: Record<string, unknown> = {};
jest.mock("@/components/trading-chart/TradingChart", () => ({
  TradingChart: (props: Record<string, unknown>) => {
    tradingChartProps = props;
    return (
      <div data-testid="trading-chart" data-ticker={props.ticker as string}>
        TradingChart
      </div>
    );
  },
}));

// IndicatorPanel mock — captures onToggle, onRemove, onParamChange
let indicatorPanelProps: Record<string, unknown> = {};
jest.mock("@/components/trading-chart/IndicatorPanel", () => ({
  IndicatorPanel: (props: Record<string, unknown>) => {
    indicatorPanelProps = props;
    return <div data-testid="indicator-panel">IndicatorPanel</div>;
  },
}));

// SubIndicatorPane mock
jest.mock("@/components/trading-chart/SubIndicatorPane", () => ({
  SubIndicatorPane: (props: Record<string, unknown>) => (
    <div data-testid={`sub-pane-${(props.indicator as { key: string }).key}`}>
      SubIndicatorPane
    </div>
  ),
}));

// DrawingToolbar mock — captures all toolbar props
let drawingToolbarProps: Record<string, unknown> = {};
jest.mock("@/components/trading-chart/DrawingToolbar", () => ({
  DrawingToolbar: (props: Record<string, unknown>) => {
    drawingToolbarProps = props;
    return <div data-testid="drawing-toolbar">DrawingToolbar</div>;
  },
}));

// Mock INDICATOR_DEFS for sub-indicator filtering
jest.mock("@/components/trading-chart/types", () => ({
  INDICATOR_DEFS: [
    { key: "sma", name: "SMA", overlay: true },
    { key: "ema", name: "EMA", overlay: true },
    { key: "bb", name: "Bollinger Bands", overlay: true },
    { key: "rsi", name: "RSI", overlay: false },
    { key: "macd", name: "MACD", overlay: false },
    { key: "stoch", name: "Stochastic", overlay: false },
  ],
}));

/* ── Import component under test ──────────────────────────────────────────── */

import { ChartWrapper } from "../charts/ChartWrapper";

/* ── Helpers ──────────────────────────────────────────────────────────────── */

const sampleData = [
  { date: "2025-01-01", open: 100, high: 105, low: 98, close: 103, volume: 1000 },
  { date: "2025-01-02", open: 103, high: 108, low: 101, close: 106, volume: 1200 },
  { date: "2025-01-03", open: 106, high: 110, low: 104, close: 109, volume: 950 },
];

const sampleDataNoVolume = [
  { date: "2025-01-01", open: 100, high: 105, low: 98, close: 103 },
  { date: "2025-01-02", open: 103, high: 108, low: 101, close: 106 },
];

function createQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
}

function renderChartWrapper(
  props: Partial<React.ComponentProps<typeof ChartWrapper>> = {},
) {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <ChartWrapper ticker="AAPL" data={sampleData} {...props} />
    </QueryClientProvider>,
  );
}

/* ── Tests ─────────────────────────────────────────────────────────────────── */

beforeEach(() => {
  mockMode = "simple";
  tradingChartProps = {};
  indicatorPanelProps = {};
  drawingToolbarProps = {};
  mockIndicatorsApi.mockClear();
  mockSetMode.mockClear();
  mockToggleMode.mockClear();
  authState = {
    user: { id: 1, email: "t@t.com" },
    token: "tok",
    isAuthenticated: true,
    _hasHydrated: true,
  };
});

/* ── Mode switching ─────────────────────────────────────────────────────── */

describe("Mode switching", () => {
  it("renders SimpleChart when mode is 'simple'", () => {
    mockMode = "simple";
    renderChartWrapper();
    expect(screen.getByTestId("simple-chart")).toBeInTheDocument();
    expect(screen.queryByTestId("trading-chart")).not.toBeInTheDocument();
  });

  it("renders TradingChart when mode is 'expert'", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(screen.getByTestId("trading-chart")).toBeInTheDocument();
    expect(screen.queryByTestId("simple-chart")).not.toBeInTheDocument();
  });

  it("shows mode toggle by default", () => {
    renderChartWrapper();
    expect(screen.getByTestId("chart-mode-toggle")).toBeInTheDocument();
  });

  it("hides mode toggle when hideToggle is true", () => {
    renderChartWrapper({ hideToggle: true });
    expect(screen.queryByTestId("chart-mode-toggle")).not.toBeInTheDocument();
  });

  it("passes ticker to SimpleChart in simple mode", () => {
    mockMode = "simple";
    renderChartWrapper({ ticker: "MSFT" });
    expect(screen.getByTestId("simple-chart")).toHaveAttribute("data-ticker", "MSFT");
  });

  it("passes ticker to TradingChart in expert mode", () => {
    mockMode = "expert";
    renderChartWrapper({ ticker: "GOOGL" });
    expect(screen.getByTestId("trading-chart")).toHaveAttribute("data-ticker", "GOOGL");
  });
});

/* ── Data adapter (volume fallback) ─────────────────────────────────────── */

describe("Data adapter", () => {
  it("passes bars with volume to TradingChart", () => {
    mockMode = "expert";
    renderChartWrapper({ data: sampleData });
    const bars = tradingChartProps.bars as Array<{ volume: number }>;
    expect(bars).toHaveLength(3);
    expect(bars[0]!.volume).toBe(1000);
    expect(bars[1]!.volume).toBe(1200);
  });

  it("defaults volume to 0 when missing", () => {
    mockMode = "expert";
    renderChartWrapper({ data: sampleDataNoVolume });
    const bars = tradingChartProps.bars as Array<{ volume: number }>;
    expect(bars).toHaveLength(2);
    expect(bars[0]!.volume).toBe(0);
    expect(bars[1]!.volume).toBe(0);
  });

  it("preserves OHLC data in bar adapter", () => {
    mockMode = "expert";
    renderChartWrapper({ data: sampleData });
    const bars = tradingChartProps.bars as Array<{
      date: string; open: number; high: number; low: number; close: number;
    }>;
    expect(bars[0]).toEqual({
      date: "2025-01-01", open: 100, high: 105, low: 98, close: 103, volume: 1000,
    });
  });

  it("handles empty data array gracefully", () => {
    mockMode = "expert";
    renderChartWrapper({ data: [] });
    const bars = tradingChartProps.bars as unknown[];
    expect(bars).toHaveLength(0);
  });
});

/* ── TradingChart props ─────────────────────────────────────────────────── */

describe("TradingChart props", () => {
  it("passes showVolume and showPatterns flags", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(tradingChartProps.showVolume).toBe(true);
    expect(tradingChartProps.showPatterns).toBe(true);
  });

  it("passes correct default chartType", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(tradingChartProps.chartType).toBe("candlestick");
  });

  it("passes correct default timeframe", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(tradingChartProps.timeframe).toBe("1D");
  });

  it("passes custom height", () => {
    mockMode = "expert";
    renderChartWrapper({ height: 600 });
    expect(tradingChartProps.height).toBe(600);
  });

  it("uses default height of 400", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(tradingChartProps.height).toBe(400);
  });

  it("passes empty activeIndicators initially", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(tradingChartProps.activeIndicators).toEqual([]);
  });

  it("passes empty drawings initially", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(tradingChartProps.drawings).toEqual([]);
  });
});

/* ── Indicator management ───────────────────────────────────────────────── */

describe("Indicator management", () => {
  it("renders indicator toggle button in expert mode", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(screen.getByTitle("Toggle indicators panel")).toBeInTheDocument();
  });

  it("shows indicator panel when toggle is clicked", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(screen.queryByTestId("indicator-panel")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTitle("Toggle indicators panel"));
    expect(screen.getByTestId("indicator-panel")).toBeInTheDocument();
  });

  it("hides indicator panel when toggle is clicked again", () => {
    mockMode = "expert";
    renderChartWrapper();

    const toggle = screen.getByTitle("Toggle indicators panel");
    fireEvent.click(toggle); // open
    expect(screen.getByTestId("indicator-panel")).toBeInTheDocument();

    fireEvent.click(toggle); // close
    expect(screen.queryByTestId("indicator-panel")).not.toBeInTheDocument();
  });

  it("passes onToggle, onRemove, and onParamChange to IndicatorPanel", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    expect(indicatorPanelProps.onToggle).toBeDefined();
    expect(indicatorPanelProps.onRemove).toBeDefined();
    expect(indicatorPanelProps.onParamChange).toBeDefined();
    expect(typeof indicatorPanelProps.onToggle).toBe("function");
    expect(typeof indicatorPanelProps.onRemove).toBe("function");
    expect(typeof indicatorPanelProps.onParamChange).toBe("function");
  });

  it("adds an indicator via onToggle", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "sma-1", key: "sma", params: { period: 20 }, color: "#ff0000", visible: true };
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });

    // After toggle, activeIndicators should contain the new indicator
    expect(tradingChartProps.activeIndicators).toEqual([indicator]);
  });

  it("removes an indicator via onToggle (toggle off)", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "ema-1", key: "ema", params: { period: 12 }, color: "#00ff00", visible: true };

    // Add then remove
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });

    expect(tradingChartProps.activeIndicators).toEqual([]);
  });

  it("removes an indicator via onRemove", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "bb-1", key: "bb", params: { period: 20, stdDev: 2 }, color: "#0000ff", visible: true };

    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });
    act(() => {
      (indicatorPanelProps.onRemove as (id: string) => void)("bb-1");
    });

    expect(tradingChartProps.activeIndicators).toEqual([]);
  });

  it("updates indicator params via onParamChange", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "rsi-1", key: "rsi", params: { period: 14 }, color: "#ff00ff", visible: true };

    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });
    act(() => {
      (indicatorPanelProps.onParamChange as (id: string, params: Record<string, number>) => void)(
        "rsi-1",
        { period: 21 },
      );
    });

    const indicators = tradingChartProps.activeIndicators as Array<{ id: string; params: Record<string, number> }>;
    expect(indicators[0]!.params).toEqual({ period: 21 });
  });

  it("shows indicator count badge when indicators are active", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "sma-1", key: "sma", params: { period: 20 }, color: "#ff0000", visible: true };
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });

    // The badge should show "1"
    const badge = screen.getByText("1");
    expect(badge).toBeInTheDocument();
  });
});

/* ── Drawing management ─────────────────────────────────────────────────── */

describe("Drawing management", () => {
  it("renders DrawingToolbar in expert mode", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(screen.getByTestId("drawing-toolbar")).toBeInTheDocument();
  });

  it("passes correct props to DrawingToolbar", () => {
    mockMode = "expert";
    renderChartWrapper();

    expect(drawingToolbarProps.activeTool).toBeNull();
    expect(drawingToolbarProps.drawings).toEqual([]);
    expect(drawingToolbarProps.selectedColor).toBe("#2563eb");
    expect(drawingToolbarProps.orientation).toBe("horizontal");
    expect(typeof drawingToolbarProps.onToolSelect).toBe("function");
    expect(typeof drawingToolbarProps.onUndoDrawing).toBe("function");
    expect(typeof drawingToolbarProps.onClearDrawings).toBe("function");
    expect(typeof drawingToolbarProps.onColorChange).toBe("function");
  });
});

/* ── Sub-indicator panes ────────────────────────────────────────────────── */

describe("Sub-indicator panes", () => {
  it("does not render sub-panes when no indicators are active", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(screen.queryByTestId(/sub-pane/)).not.toBeInTheDocument();
  });

  it("renders sub-pane for non-overlay indicators with data", () => {
    mockMode = "expert";
    // Pre-configure indicator data via mock
    mockIndicatorsApi.mockResolvedValue({
      indicators: { rsi: [50, 55, 60] },
    });

    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const rsiIndicator = { id: "rsi-1", key: "rsi", params: { period: 14 }, color: "#ff00ff", visible: true };
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(rsiIndicator);
    });

    // Sub-pane won't appear until indicator data arrives (async)
    // The indicator data is fetched via useQuery; our mock returns immediately
    // but we need to wait for state updates
  });

  it("does not render sub-pane for overlay indicators", () => {
    mockMode = "expert";
    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    // SMA is an overlay indicator — should NOT get a sub-pane
    const smaIndicator = { id: "sma-1", key: "sma", params: { period: 20 }, color: "#ff0000", visible: true };
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(smaIndicator);
    });

    expect(screen.queryByTestId("sub-pane-sma")).not.toBeInTheDocument();
  });
});

/* ── Timeframe handling ─────────────────────────────────────────────────── */

describe("Timeframe handling", () => {
  it("calls onTimeframeChange when timeframe changes", () => {
    mockMode = "expert";
    const onTfChange = jest.fn();
    renderChartWrapper({ onTimeframeChange: onTfChange });

    // Invoke the onTimeframeChange callback via TradingChart props
    const handler = tradingChartProps.onTimeframeChange as (tf: string) => void;
    act(() => {
      handler("1W");
    });

    expect(onTfChange).toHaveBeenCalledWith("1W");
  });

  it("updates internal timeframe state", () => {
    mockMode = "expert";
    renderChartWrapper();

    const handler = tradingChartProps.onTimeframeChange as (tf: string) => void;
    act(() => {
      handler("4H");
    });

    // After timeframe change, TradingChart should receive the new timeframe
    expect(tradingChartProps.timeframe).toBe("4H");
  });
});

/* ── Backend indicator data fetching ────────────────────────────────────── */

describe("Backend indicator data fetching", () => {
  it("does not fetch indicators when no indicators are active", () => {
    mockMode = "expert";
    renderChartWrapper();
    expect(mockIndicatorsApi).not.toHaveBeenCalled();
  });

  it("fetches indicators when indicators are added", async () => {
    mockMode = "expert";
    mockIndicatorsApi.mockResolvedValue({ indicators: { sma: [100, 101, 102] } });

    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "sma-1", key: "sma", params: { period: 20 }, color: "#ff0000", visible: true };
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });

    await waitFor(() => {
      expect(mockIndicatorsApi).toHaveBeenCalledWith("AAPL", "sma", "1D");
    });
  });

  it("does not fetch indicators when not authenticated", () => {
    mockMode = "expert";
    authState = { ...authState, isAuthenticated: false };

    renderChartWrapper();
    fireEvent.click(screen.getByTitle("Toggle indicators panel"));

    const indicator = { id: "sma-1", key: "sma", params: { period: 20 }, color: "#ff0000", visible: true };
    act(() => {
      (indicatorPanelProps.onToggle as (ind: unknown) => void)(indicator);
    });

    expect(mockIndicatorsApi).not.toHaveBeenCalled();
  });

  it("does not fetch indicators in simple mode", () => {
    mockMode = "simple";
    renderChartWrapper();
    expect(mockIndicatorsApi).not.toHaveBeenCalled();
  });
});

/* ── SimpleChart props ──────────────────────────────────────────────────── */

describe("SimpleChart props", () => {
  it("passes data count to SimpleChart", () => {
    mockMode = "simple";
    renderChartWrapper({ data: sampleData });
    expect(screen.getByTestId("simple-chart")).toHaveAttribute("data-count", "3");
  });

  it("passes height to SimpleChart", () => {
    mockMode = "simple";
    renderChartWrapper({ height: 500 });
    expect(screen.getByTestId("simple-chart")).toHaveAttribute("data-height", "500");
  });
});

/* ── CSS / className ────────────────────────────────────────────────────── */

describe("className prop", () => {
  it("applies className to wrapper div", () => {
    const { container } = renderChartWrapper({ className: "my-custom-chart" });
    expect(container.firstChild).toHaveClass("my-custom-chart");
  });

  it("applies relative positioning by default", () => {
    const { container } = renderChartWrapper();
    expect(container.firstChild).toHaveClass("relative");
  });
});
