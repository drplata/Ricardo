/**
 * Tests for Charts.tsx — canvas-based chart components.
 */
import React from "react";
import { render, screen } from "@testing-library/react";

// Mock canvas context — jsdom doesn't provide a real one
const mockCtx = {
  clearRect: jest.fn(),
  beginPath: jest.fn(),
  moveTo: jest.fn(),
  lineTo: jest.fn(),
  stroke: jest.fn(),
  fill: jest.fn(),
  closePath: jest.fn(),
  arc: jest.fn(),
  fillRect: jest.fn(),
  fillText: jest.fn(),
  measureText: jest.fn((text: string) => ({ width: text.length * 7 })),
  createLinearGradient: jest.fn(() => ({
    addColorStop: jest.fn(),
  })),
  scale: jest.fn(),
  setLineDash: jest.fn(),
  save: jest.fn(),
  restore: jest.fn(),
  font: "",
  fillStyle: "",
  strokeStyle: "",
  lineWidth: 1,
  textAlign: "left" as CanvasTextAlign,
};

HTMLCanvasElement.prototype.getContext = jest.fn(() => mockCtx) as any;
HTMLCanvasElement.prototype.getBoundingClientRect = jest.fn(() => ({
  width: 300,
  height: 200,
  top: 0,
  left: 0,
  bottom: 200,
  right: 300,
  x: 0,
  y: 0,
  toJSON: () => {},
}));

import {
  SPYSparkline,
  SPYChart,
  SectorBarChart,
  SimpleLineChart,
  DonutChart,
} from "@/components/Charts";

describe("SPYSparkline", () => {
  it("renders a canvas element with correct aria-label", () => {
    const data = [
      { date: "2025-01-01", value: 100 },
      { date: "2025-01-02", value: 105 },
      { date: "2025-01-03", value: 103 },
    ];
    render(<SPYSparkline data={data} />);
    const canvas = screen.getByRole("img", { name: /sparkline/i });
    expect(canvas).toBeInTheDocument();
    expect(canvas.tagName).toBe("CANVAS");
  });

  it("renders with empty data without crashing", () => {
    render(<SPYSparkline data={[]} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("accepts a className prop", () => {
    const data = [{ date: "2025-01-01", value: 100 }];
    render(<SPYSparkline data={data} className="custom-class" />);
    const canvas = screen.getByRole("img");
    expect(canvas.className).toContain("custom-class");
  });
});

describe("SPYChart", () => {
  it("renders with aria-label and default height", () => {
    const data = [
      { date: "2025-01-01", value: 100, ma20: 98 },
      { date: "2025-01-02", value: 105, ma20: 99 },
    ];
    render(<SPYChart data={data} />);
    const canvas = screen.getByRole("img", { name: /moving average/i });
    expect(canvas).toBeInTheDocument();
    expect(canvas).toHaveStyle({ height: "300px" });
  });

  it("renders with custom height", () => {
    const data = [{ date: "2025-01-01", value: 100 }];
    render(<SPYChart data={data} height={400} />);
    const canvas = screen.getByRole("img");
    expect(canvas).toHaveStyle({ height: "400px" });
  });

  it("handles empty data gracefully", () => {
    render(<SPYChart data={[]} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
});

describe("SectorBarChart", () => {
  it("renders a canvas with sector chart aria-label", () => {
    const data = [
      { name: "Technology", value: 5.2 },
      { name: "Healthcare", value: -1.3 },
      { name: "Energy", value: 3.1 },
    ];
    render(<SectorBarChart data={data} />);
    const canvas = screen.getByRole("img", { name: /sector/i });
    expect(canvas).toBeInTheDocument();
  });

  it("renders with custom height", () => {
    const data = [{ name: "Tech", value: 2.0 }];
    render(<SectorBarChart data={data} height={500} />);
    expect(screen.getByRole("img")).toHaveStyle({ height: "500px" });
  });

  it("handles empty data", () => {
    render(<SectorBarChart data={[]} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
});

describe("SimpleLineChart", () => {
  it("renders a canvas with line chart aria-label", () => {
    render(<SimpleLineChart data={[10, 20, 15, 25]} />);
    const canvas = screen.getByRole("img", { name: /line chart/i });
    expect(canvas).toBeInTheDocument();
  });

  it("uses default height of 100", () => {
    render(<SimpleLineChart data={[1, 2, 3]} />);
    expect(screen.getByRole("img")).toHaveStyle({ height: "100px" });
  });

  it("accepts a custom color prop", () => {
    render(<SimpleLineChart data={[1, 2]} color="#ff0000" />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("handles empty array gracefully", () => {
    render(<SimpleLineChart data={[]} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
});

describe("DonutChart", () => {
  it("renders a canvas with donut chart aria-label", () => {
    const data = [
      { name: "Stocks", value: 60, color: "#3b82f6" },
      { name: "Bonds", value: 30, color: "#22c55e" },
      { name: "Cash", value: 10, color: "#f59e0b" },
    ];
    render(<DonutChart data={data} />);
    const canvas = screen.getByRole("img", { name: /donut/i });
    expect(canvas).toBeInTheDocument();
  });

  it("uses default size of 200", () => {
    const data = [{ name: "A", value: 100, color: "#000" }];
    render(<DonutChart data={data} />);
    expect(screen.getByRole("img")).toHaveStyle({ width: "200px", height: "200px" });
  });

  it("accepts custom size", () => {
    const data = [{ name: "A", value: 100, color: "#000" }];
    render(<DonutChart data={data} size={300} />);
    expect(screen.getByRole("img")).toHaveStyle({ width: "300px", height: "300px" });
  });

  it("handles empty data", () => {
    render(<DonutChart data={[]} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
  });
});
