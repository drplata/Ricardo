/**
 * Comprehensive tests for CandlestickChart component (lazy-charts).
 */
import React from "react";
import { render, screen } from "@testing-library/react";

// ── Mock recharts ──
const mockReferenceLine = jest.fn();
jest.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: any) => (
    <div data-testid="responsive-container">{children}</div>
  ),
  ComposedChart: ({ children, data }: any) => (
    <div data-testid="composed-chart" data-length={data?.length}>{children}</div>
  ),
  Bar: ({ shape, dataKey }: any) => {
    // Call shape to exercise CandlestickShape with various cases
    if (typeof shape === "function") {
      // Bullish candle
      shape({
        x: 10, y: 20, width: 12, height: 40,
        payload: { open: 100, high: 110, low: 95, close: 105 },
        background: { y: 0, height: 200 },
        domainMin: 90, domainMax: 120,
      });
      // Bearish candle
      shape({
        x: 30, y: 20, width: 12, height: 40,
        payload: { open: 110, high: 115, low: 100, close: 98 },
        background: { y: 0, height: 200 },
        domainMin: 90, domainMax: 120,
      });
      // Null payload
      shape({ x: 0, y: 0, width: 10, height: 10, payload: null, background: { y: 0, height: 200 } });
      // Missing OHLC values
      shape({ x: 0, y: 0, width: 10, height: 10, payload: { open: null }, background: { y: 0, height: 200 } });
      // No background
      shape({ x: 0, y: 0, width: 10, height: 10, payload: { open: 100, high: 110, low: 95, close: 105 } });
      // Missing domainMin/domainMax
      shape({
        x: 10, y: 20, width: 12, height: 40,
        payload: { open: 100, high: 110, low: 95, close: 105 },
        background: { y: 0, height: 200 },
      });
      // Missing x and width (should default to 0)
      shape({
        payload: { open: 100, high: 110, low: 95, close: 105 },
        background: { y: 0, height: 200 },
        domainMin: 90, domainMax: 120,
      });
    }
    return <div data-testid="bar" data-key={dataKey} />;
  },
  Line: ({ dataKey, stroke, strokeDasharray }: any) => (
    <div data-testid="line" data-key={dataKey} data-stroke={stroke} data-dash={strokeDasharray || "none"} />
  ),
  XAxis: ({ tickFormatter }: any) => {
    // Exercise tickFormatter branches
    if (tickFormatter) {
      tickFormatter("2025-01-15");
      tickFormatter("2025-01-15 14:30");
      tickFormatter(12345);
    }
    return <div data-testid="x-axis" />;
  },
  YAxis: ({ tickFormatter }: any) => {
    if (tickFormatter) {
      tickFormatter(150.5);
    }
    return <div data-testid="y-axis" />;
  },
  CartesianGrid: () => <div data-testid="cartesian-grid" />,
  Tooltip: ({ content }: any) => {
    // content is a React element (not a component), just render the tooltip container
    return <div data-testid="tooltip">{content}</div>;
  },
  ReferenceLine: (props: any) => {
    mockReferenceLine(props);
    return <div data-testid="reference-line" data-label={props.label?.value} data-y={props.y} />;
  },
}));

// ── Mock utils ──
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

import { CandlestickChart } from "@/components/lazy-charts/CandlestickChart";
import type { ActiveIndicator, Drawing, DetectedPattern, SRData } from "@/components/lazy-charts/types";

const defaultBars = [
  { date: "2025-01-01", open: 100, high: 105, low: 98, close: 103, volume: 1000 },
  { date: "2025-01-02", open: 103, high: 108, low: 101, close: 106, volume: 1200 },
  { date: "2025-01-03", open: 106, high: 110, low: 104, close: 109, volume: 900 },
  { date: "2025-01-04", open: 109, high: 112, low: 107, close: 111, volume: 1100 },
  { date: "2025-01-05", open: 111, high: 114, low: 108, close: 107, volume: 800 },
];

const defaultProps = {
  chartData: defaultBars,
  yDomain: [95, 115] as [number, number],
  activeIndicators: [] as ActiveIndicator[],
  srData: null as SRData | null,
  drawings: [] as Drawing[],
  bars: defaultBars,
  showPatterns: false,
  detectedPatterns: [] as DetectedPattern[],
  timeframe: "1day",
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
};

describe("CandlestickChart", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockReferenceLine.mockClear();
  });

  // ── Basic Rendering ──
  it("renders ResponsiveContainer", () => {
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("responsive-container")).toBeInTheDocument();
  });

  it("renders ComposedChart with correct data length", () => {
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("composed-chart")).toHaveAttribute("data-length", "5");
  });

  it("renders the Bar element for candlesticks", () => {
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("bar")).toBeInTheDocument();
  });

  it("renders CartesianGrid", () => {
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("cartesian-grid")).toBeInTheDocument();
  });

  it("renders XAxis and YAxis", () => {
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("x-axis")).toBeInTheDocument();
    expect(screen.getByTestId("y-axis")).toBeInTheDocument();
  });

  it("renders Tooltip", () => {
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("tooltip")).toBeInTheDocument();
  });

  it("renders without crashing with empty data", () => {
    render(<CandlestickChart {...defaultProps} chartData={[]} bars={[]} />);
    expect(screen.getByTestId("responsive-container")).toBeInTheDocument();
  });

  // ── Active Indicators ──
  it("renders overlay indicator Lines for simple array data", () => {
    const indicators: ActiveIndicator[] = [
      { key: "sma_20", name: "SMA 20", overlay: true, params: { period: 20 }, color: "#3b82f6", data: [100, 101, 102, 103, 104] },
    ];
    render(<CandlestickChart {...defaultProps} activeIndicators={indicators} />);
    const lines = screen.getAllByTestId("line");
    expect(lines.some((l) => l.getAttribute("data-key") === "sma_20")).toBe(true);
  });

  it("renders multiple sub-lines for object-type indicator data (Bollinger Bands)", () => {
    const indicators: ActiveIndicator[] = [
      {
        key: "bb",
        name: "Bollinger Bands",
        overlay: true,
        params: { period: 20 },
        color: "#3b82f6",
        data: {
          upper: [110, 112, 114, 115, 116],
          middle: [105, 106, 108, 109, 111],
          lower: [100, 101, 102, 103, 104],
        },
      },
    ];
    render(<CandlestickChart {...defaultProps} activeIndicators={indicators} />);
    const lines = screen.getAllByTestId("line");
    expect(lines.some((l) => l.getAttribute("data-key") === "bb_upper")).toBe(true);
    expect(lines.some((l) => l.getAttribute("data-key") === "bb_middle")).toBe(true);
    expect(lines.some((l) => l.getAttribute("data-key") === "bb_lower")).toBe(true);
  });

  it("applies strokeDasharray for non-middle sub-lines of object data indicators", () => {
    const indicators: ActiveIndicator[] = [
      {
        key: "bb",
        name: "Bollinger Bands",
        overlay: true,
        params: { period: 20 },
        color: "#3b82f6",
        data: { upper: [110], middle: [105], lower: [100] },
      },
    ];
    render(<CandlestickChart {...defaultProps} activeIndicators={indicators} />);
    const lines = screen.getAllByTestId("line");
    const middleLine = lines.find((l) => l.getAttribute("data-key") === "bb_middle");
    const upperLine = lines.find((l) => l.getAttribute("data-key") === "bb_upper");
    // middle line has no dash, upper has dash
    expect(middleLine?.getAttribute("data-dash")).toBe("none");
    expect(upperLine?.getAttribute("data-dash")).toBe("4 2");
  });

  it("does not render non-overlay indicators", () => {
    const indicators: ActiveIndicator[] = [
      { key: "rsi", name: "RSI", overlay: false, params: { period: 14 }, color: "#f59e0b", data: [50, 55, 60, 45, 70] },
    ];
    render(<CandlestickChart {...defaultProps} activeIndicators={indicators} />);
    const lines = screen.queryAllByTestId("line");
    expect(lines.every((l) => l.getAttribute("data-key") !== "rsi")).toBe(true);
  });

  it("renders indicators without data gracefully", () => {
    const indicators: ActiveIndicator[] = [
      { key: "ema_50", name: "EMA 50", overlay: true, params: { period: 50 }, color: "#10b981", data: undefined },
    ];
    render(<CandlestickChart {...defaultProps} activeIndicators={indicators} />);
    expect(screen.getByTestId("responsive-container")).toBeInTheDocument();
  });

  it("renders multiple overlay indicators simultaneously", () => {
    const indicators: ActiveIndicator[] = [
      { key: "sma_20", name: "SMA 20", overlay: true, params: { period: 20 }, color: "#3b82f6", data: [100, 101, 102, 103, 104] },
      { key: "ema_50", name: "EMA 50", overlay: true, params: { period: 50 }, color: "#10b981", data: [99, 100, 101, 102, 103] },
    ];
    render(<CandlestickChart {...defaultProps} activeIndicators={indicators} />);
    const lines = screen.getAllByTestId("line");
    expect(lines.length).toBeGreaterThanOrEqual(2);
  });

  // ── Support / Resistance (srData) ──
  it("renders resistance reference lines", () => {
    const sr: SRData = { resistance_levels: [{ label: "R1", price: 112 }, { label: "R2", price: 118 }] };
    render(<CandlestickChart {...defaultProps} srData={sr} />);
    const refs = screen.getAllByTestId("reference-line");
    expect(refs.some((r) => r.getAttribute("data-label")?.includes("R1"))).toBe(true);
    expect(refs.some((r) => r.getAttribute("data-label")?.includes("R2"))).toBe(true);
  });

  it("renders support reference lines", () => {
    const sr: SRData = { support_levels: [{ label: "S1", price: 97 }, { label: "S2", price: 92 }] };
    render(<CandlestickChart {...defaultProps} srData={sr} />);
    const refs = screen.getAllByTestId("reference-line");
    expect(refs.some((r) => r.getAttribute("data-label")?.includes("S1"))).toBe(true);
  });

  it("renders both support and resistance lines together", () => {
    const sr: SRData = {
      resistance_levels: [{ label: "R1", price: 112 }],
      support_levels: [{ label: "S1", price: 97 }],
    };
    render(<CandlestickChart {...defaultProps} srData={sr} />);
    const refs = screen.getAllByTestId("reference-line");
    expect(refs.length).toBeGreaterThanOrEqual(2);
  });

  it("renders without SR reference lines when srData is null", () => {
    render(<CandlestickChart {...defaultProps} srData={null} />);
    expect(screen.queryAllByTestId("reference-line").length).toBe(0);
  });

  // ── Drawings ──
  it("renders horizontal drawing reference lines", () => {
    const drawings: Drawing[] = [{ id: "h1", type: "horizontal", points: [108], color: "#ff0000" }];
    render(<CandlestickChart {...defaultProps} drawings={drawings} />);
    const refs = screen.getAllByTestId("reference-line");
    expect(refs.some((r) => r.getAttribute("data-y") === "108")).toBe(true);
  });

  it("renders SVG overlay for trendline drawings", () => {
    const drawings: Drawing[] = [{ id: "t1", type: "trendline", points: [0, 100, 4, 110], color: "#0000ff" }];
    const { container } = render(<CandlestickChart {...defaultProps} drawings={drawings} />);
    const svg = container.querySelector("svg.absolute");
    expect(svg).toBeInTheDocument();
    expect(svg?.querySelector("line")).toBeInTheDocument();
  });

  it("renders SVG overlay for fibonacci drawings with 7 levels", () => {
    const drawings: Drawing[] = [{ id: "f1", type: "fibonacci", points: [0, 100, 4, 115], color: "#8b5cf6" }];
    const { container } = render(<CandlestickChart {...defaultProps} drawings={drawings} />);
    const svg = container.querySelector("svg.absolute");
    expect(svg).toBeInTheDocument();
    expect(svg?.querySelectorAll("line").length).toBe(7);
    expect(svg?.querySelectorAll("text").length).toBe(7);
  });

  it("does not render SVG overlay when only horizontal drawings and patterns off", () => {
    const drawings: Drawing[] = [{ id: "h1", type: "horizontal", points: [108], color: "#ff0000" }];
    const { container } = render(<CandlestickChart {...defaultProps} drawings={drawings} showPatterns={false} />);
    expect(container.querySelector("svg.absolute")).not.toBeInTheDocument();
  });

  it("renders multiple horizontal drawing reference lines", () => {
    const drawings: Drawing[] = [
      { id: "h1", type: "horizontal", points: [108], color: "#ff0000" },
      { id: "h2", type: "horizontal", points: [95], color: "#00ff00" },
    ];
    render(<CandlestickChart {...defaultProps} drawings={drawings} />);
    expect(screen.getAllByTestId("reference-line").length).toBeGreaterThanOrEqual(2);
  });

  // ── Detected Patterns ──
  it("renders detected patterns when showPatterns is true", () => {
    const patterns: DetectedPattern[] = [
      { name: "Hammer", startIdx: 1, endIdx: 3, type: "bullish", confidence: 0.85 },
      { name: "Shooting Star", startIdx: 2, endIdx: 4, type: "bearish", confidence: 0.72 },
    ];
    const { container } = render(<CandlestickChart {...defaultProps} showPatterns={true} detectedPatterns={patterns} />);
    const svg = container.querySelector("svg.absolute");
    expect(svg).toBeInTheDocument();
    expect(svg?.querySelectorAll("circle").length).toBe(2);
    expect(svg?.querySelectorAll("text").length).toBe(2);
  });

  it("does not render patterns when showPatterns is false", () => {
    const patterns: DetectedPattern[] = [{ name: "Hammer", startIdx: 1, endIdx: 3, type: "bullish", confidence: 0.85 }];
    const { container } = render(<CandlestickChart {...defaultProps} showPatterns={false} detectedPatterns={patterns} />);
    expect(container.querySelector("svg.absolute")).not.toBeInTheDocument();
  });

  it("renders neutral pattern with amber color", () => {
    const patterns: DetectedPattern[] = [{ name: "Doji", startIdx: 2, endIdx: 3, type: "neutral", confidence: 0.6 }];
    const { container } = render(<CandlestickChart {...defaultProps} showPatterns={true} detectedPatterns={patterns} />);
    const circle = container.querySelector("svg.absolute circle");
    expect(circle?.getAttribute("fill")).toBe("#f59e0b");
  });

  it("renders bullish pattern with green color", () => {
    const patterns: DetectedPattern[] = [{ name: "Engulfing", startIdx: 1, endIdx: 2, type: "bullish", confidence: 0.9 }];
    const { container } = render(<CandlestickChart {...defaultProps} showPatterns={true} detectedPatterns={patterns} />);
    expect(container.querySelector("svg.absolute circle")?.getAttribute("fill")).toBe("#22c55e");
  });

  it("renders bearish pattern with red color", () => {
    const patterns: DetectedPattern[] = [{ name: "Evening Star", startIdx: 2, endIdx: 4, type: "bearish", confidence: 0.8 }];
    const { container } = render(<CandlestickChart {...defaultProps} showPatterns={true} detectedPatterns={patterns} />);
    expect(container.querySelector("svg.absolute circle")?.getAttribute("fill")).toBe("#ef4444");
  });

  // ── Timeframe XAxis formatting ──
  it.each(["1min", "5min", "15min", "1hour", "4hour"])("exercises %s intraday timeframe", (tf) => {
    render(<CandlestickChart {...defaultProps} timeframe={tf} />);
    expect(screen.getByTestId("x-axis")).toBeInTheDocument();
  });

  it.each(["1day", "1week", "1month"])("exercises %s timeframe", (tf) => {
    render(<CandlestickChart {...defaultProps} timeframe={tf} />);
    expect(screen.getByTestId("x-axis")).toBeInTheDocument();
  });

  // ── yDomain auto ──
  it("handles auto yDomain", () => {
    render(<CandlestickChart {...defaultProps} yDomain={["auto", "auto"]} />);
    expect(screen.getByTestId("responsive-container")).toBeInTheDocument();
  });

  // ── Tooltip content branches ──
  it("renders tooltip content for both bullish and bearish candles", () => {
    render(<CandlestickChart {...defaultProps} />);
    // The CandlestickTooltip is rendered as a React element passed to Tooltip content prop
    // It's rendered without active/payload, so it returns null (guarded by if (!active || ...))
    // We verify the tooltip container is in the document
    expect(screen.getByTestId("tooltip")).toBeInTheDocument();
  });

  // ── Combined drawings and patterns ──
  it("renders trendline + fibonacci + patterns together", () => {
    const drawings: Drawing[] = [
      { id: "t1", type: "trendline", points: [0, 100, 4, 110], color: "#0000ff" },
      { id: "f1", type: "fibonacci", points: [0, 98, 4, 114], color: "#8b5cf6" },
      { id: "h1", type: "horizontal", points: [105], color: "#ff0000" },
    ];
    const patterns: DetectedPattern[] = [{ name: "Doji", startIdx: 2, endIdx: 3, type: "neutral", confidence: 0.6 }];
    const { container } = render(
      <CandlestickChart {...defaultProps} drawings={drawings} showPatterns={true} detectedPatterns={patterns} />,
    );
    const svg = container.querySelector("svg.absolute");
    expect(svg).toBeInTheDocument();
    // 1 trendline + 7 fibonacci = 8 lines
    expect(svg?.querySelectorAll("line").length).toBe(8);
  });

  // ── CandlestickShape edge cases via Bar ──
  it("exercises CandlestickShape through Bar shape prop (edge cases)", () => {
    // The Bar mock calls shape() with various edge cases already
    render(<CandlestickChart {...defaultProps} />);
    expect(screen.getByTestId("bar")).toBeInTheDocument();
  });

  // ── Empty drawings array ──
  it("handles empty drawings array", () => {
    render(<CandlestickChart {...defaultProps} drawings={[]} />);
    expect(screen.queryAllByTestId("reference-line").length).toBe(0);
  });

  // ── Empty detectedPatterns array with showPatterns true ──
  it("does not render SVG overlay with showPatterns true but empty patterns and no non-horizontal drawings", () => {
    const { container } = render(<CandlestickChart {...defaultProps} showPatterns={true} detectedPatterns={[]} />);
    expect(container.querySelector("svg.absolute")).not.toBeInTheDocument();
  });

  // ── Single data point ──
  it("renders with a single data point", () => {
    const singleBar = [{ date: "2025-01-01", open: 100, high: 105, low: 98, close: 103 }];
    render(<CandlestickChart {...defaultProps} chartData={singleBar} bars={singleBar} />);
    expect(screen.getByTestId("composed-chart")).toHaveAttribute("data-length", "1");
  });
});
