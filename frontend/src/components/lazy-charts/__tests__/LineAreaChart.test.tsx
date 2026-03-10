/**
 * Comprehensive tests for LineAreaChart component.
 */
import React from "react";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Mock recharts — render simplified elements with data attributes
jest.mock("recharts", () => {
  const React = require("react");
  return {
    ResponsiveContainer: ({ children }: any) => <div data-testid="responsive-container">{children}</div>,
    ComposedChart: ({ children, data, ...rest }: any) => (
      <div data-testid="composed-chart" data-count={data?.length ?? 0}>{children}</div>
    ),
    Line: (props: any) => <div data-testid={`line-${props.dataKey}`} data-stroke={props.stroke} data-dash={props.strokeDasharray || ""} />,
    Area: (props: any) => <div data-testid={`area-${props.dataKey}`} data-stroke={props.stroke} />,
    XAxis: () => <div data-testid="x-axis" />,
    YAxis: () => <div data-testid="y-axis" />,
    CartesianGrid: () => <div data-testid="cartesian-grid" />,
    Tooltip: () => <div data-testid="tooltip" />,
    ReferenceLine: (props: any) => (
      <div data-testid={`reference-line-${props.y}`} data-stroke={props.stroke} />
    ),
  };
});

import { LineAreaChart, LineAreaChartProps } from "@/components/lazy-charts/LineAreaChart";

const baseData = [
  { date: "2026-01-01", close: 150, open: 148, high: 152, low: 147 },
  { date: "2026-01-02", close: 155, open: 151, high: 156, low: 150 },
  { date: "2026-01-03", close: 153, open: 155, high: 157, low: 152 },
];

const defaultProps: LineAreaChartProps = {
  chartData: baseData,
  yDomain: ["auto", "auto"],
  chartType: "line",
  activeIndicators: [],
  srData: null,
  drawings: [],
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
};

function createWrapper() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

describe("LineAreaChart", () => {
  // ── Basic rendering ──

  it("renders ResponsiveContainer", () => {
    render(<LineAreaChart {...defaultProps} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("responsive-container")).toBeInTheDocument();
  });

  it("renders ComposedChart with correct data count", () => {
    render(<LineAreaChart {...defaultProps} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("composed-chart")).toHaveAttribute("data-count", "3");
  });

  it("renders grid, x-axis, y-axis, and tooltip", () => {
    render(<LineAreaChart {...defaultProps} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("cartesian-grid")).toBeInTheDocument();
    expect(screen.getByTestId("x-axis")).toBeInTheDocument();
    expect(screen.getByTestId("y-axis")).toBeInTheDocument();
    expect(screen.getByTestId("tooltip")).toBeInTheDocument();
  });

  // ── Chart type ──

  it("renders Line for chartType='line'", () => {
    render(<LineAreaChart {...defaultProps} chartType="line" />, { wrapper: createWrapper() });
    expect(screen.getByTestId("line-close")).toBeInTheDocument();
    expect(screen.queryByTestId("area-close")).not.toBeInTheDocument();
  });

  it("renders Area for chartType='area'", () => {
    render(<LineAreaChart {...defaultProps} chartType="area" />, { wrapper: createWrapper() });
    expect(screen.getByTestId("area-close")).toBeInTheDocument();
    expect(screen.queryByTestId("line-close")).not.toBeInTheDocument();
  });

  // ── Overlay indicators ──

  it("renders overlay indicator as a Line", () => {
    const indicators = [
      { key: "sma20", name: "SMA 20", overlay: true, params: {}, color: "#3b82f6", data: [150, 152, 153] },
    ];
    render(<LineAreaChart {...defaultProps} activeIndicators={indicators} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("line-sma20")).toBeInTheDocument();
  });

  it("does NOT render non-overlay indicators", () => {
    const indicators = [
      { key: "rsi", name: "RSI", overlay: false, params: {}, color: "#ef4444", data: [30, 45, 60] },
    ];
    render(<LineAreaChart {...defaultProps} activeIndicators={indicators} />, { wrapper: createWrapper() });
    expect(screen.queryByTestId("line-rsi")).not.toBeInTheDocument();
  });

  it("renders object-type indicator as multiple Lines (e.g., Bollinger Bands)", () => {
    const indicators = [
      {
        key: "bb",
        name: "Bollinger",
        overlay: true,
        params: {},
        color: "#3b82f6",
        data: {
          upper: [160, 162, 164],
          middle: [155, 156, 157],
          lower: [150, 151, 152],
        },
      },
    ];
    render(<LineAreaChart {...defaultProps} activeIndicators={indicators} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("line-bb_upper")).toBeInTheDocument();
    expect(screen.getByTestId("line-bb_middle")).toBeInTheDocument();
    expect(screen.getByTestId("line-bb_lower")).toBeInTheDocument();
  });

  it("applies dashed style for non-middle band sub-keys", () => {
    const indicators = [
      {
        key: "bb", name: "Bollinger", overlay: true, params: {}, color: "#3b82f6",
        data: { upper: [160], middle: [155], lower: [150] },
      },
    ];
    render(<LineAreaChart {...defaultProps} activeIndicators={indicators} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("line-bb_upper")).toHaveAttribute("data-dash", "4 2");
    expect(screen.getByTestId("line-bb_middle")).toHaveAttribute("data-dash", "");
    expect(screen.getByTestId("line-bb_lower")).toHaveAttribute("data-dash", "4 2");
  });

  it("skips overlay indicators without data", () => {
    const indicators = [
      { key: "ema", name: "EMA", overlay: true, params: {}, color: "#f59e0b" },
    ];
    render(<LineAreaChart {...defaultProps} activeIndicators={indicators} />, { wrapper: createWrapper() });
    expect(screen.queryByTestId("line-ema")).not.toBeInTheDocument();
  });

  // ── Support / Resistance reference lines ──

  it("renders resistance reference lines", () => {
    const srData = {
      resistance_levels: [
        { label: "R1", price: 160 },
        { label: "R2", price: 170 },
      ],
    };
    render(<LineAreaChart {...defaultProps} srData={srData} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("reference-line-160")).toBeInTheDocument();
    expect(screen.getByTestId("reference-line-170")).toBeInTheDocument();
    expect(screen.getByTestId("reference-line-160")).toHaveAttribute("data-stroke", "#ef4444");
  });

  it("renders support reference lines", () => {
    const srData = {
      support_levels: [
        { label: "S1", price: 140 },
      ],
    };
    render(<LineAreaChart {...defaultProps} srData={srData} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("reference-line-140")).toBeInTheDocument();
    expect(screen.getByTestId("reference-line-140")).toHaveAttribute("data-stroke", "#22c55e");
  });

  it("renders no reference lines when srData is null", () => {
    render(<LineAreaChart {...defaultProps} srData={null} />, { wrapper: createWrapper() });
    expect(screen.queryAllByTestId(/^reference-line-/).length).toBe(0);
  });

  // ── Drawings ──

  it("renders horizontal drawings as reference lines", () => {
    const drawings = [
      { id: "d1", type: "horizontal" as const, points: [155], color: "#ff6600" },
    ];
    render(<LineAreaChart {...defaultProps} drawings={drawings} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("reference-line-155")).toBeInTheDocument();
    expect(screen.getByTestId("reference-line-155")).toHaveAttribute("data-stroke", "#ff6600");
  });

  it("skips non-horizontal drawings", () => {
    const drawings = [
      { id: "d2", type: "trendline" as const, points: [150, 160], color: "#000" },
    ];
    render(<LineAreaChart {...defaultProps} drawings={drawings} />, { wrapper: createWrapper() });
    expect(screen.queryAllByTestId(/^reference-line-/).length).toBe(0);
  });

  it("renders multiple horizontal drawings", () => {
    const drawings = [
      { id: "d1", type: "horizontal" as const, points: [150], color: "#aaa" },
      { id: "d2", type: "horizontal" as const, points: [160], color: "#bbb" },
    ];
    render(<LineAreaChart {...defaultProps} drawings={drawings} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("reference-line-150")).toBeInTheDocument();
    expect(screen.getByTestId("reference-line-160")).toBeInTheDocument();
  });

  // ── Empty data ──

  it("renders without errors when chartData is empty", () => {
    render(<LineAreaChart {...defaultProps} chartData={[]} />, { wrapper: createWrapper() });
    expect(screen.getByTestId("composed-chart")).toHaveAttribute("data-count", "0");
  });
});
