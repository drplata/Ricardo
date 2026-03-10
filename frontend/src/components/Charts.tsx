"use client";

import { useEffect, useRef, useCallback } from "react";
import { cn } from "@/lib/utils";

// Shared hook: redraw canvas on container resize
function useResizeRedraw(canvasRef: React.RefObject<HTMLCanvasElement | null>, draw: () => void) {
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ro = new ResizeObserver(() => draw());
    ro.observe(canvas);
    return () => ro.disconnect();
  }, [canvasRef, draw]);
}

// Types
interface ChartDataPoint {
  date: string;
  value: number;
  ma20?: number;
}

interface SectorData {
  name: string;
  value: number;
}

// ===========================
// S&P 500 Mini Chart (Sparkline)
// ===========================
export function SPYSparkline({
  data,
  className,
}: {
  data: ChartDataPoint[];
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const draw = useCallback(() => {
    if (!canvasRef.current || !data || data.length === 0) return;

    // Filter out invalid data points
    const validData = data.filter(d => d && typeof d.value === 'number' && isFinite(d.value));
    if (validData.length === 0) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Set up canvas for high DPI
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const width = rect.width;
    const height = rect.height;
    const padding = 4;

    // Calculate min/max for scaling
    const values = validData.map((d) => d.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 1;

    // Clear canvas
    ctx.clearRect(0, 0, width, height);

    // Draw gradient fill
    const gradient = ctx.createLinearGradient(0, 0, 0, height);
    gradient.addColorStop(0, "rgba(34, 197, 94, 0.2)");
    gradient.addColorStop(1, "rgba(34, 197, 94, 0)");

    // Draw line
    ctx.beginPath();
    validData.forEach((point, i) => {
      const x = padding + (i / (validData.length - 1)) * (width - padding * 2);
      const y = height - padding - ((point.value - min) / range) * (height - padding * 2);
      if (i === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    });

    // Fill area under line
    ctx.lineTo(width - padding, height - padding);
    ctx.lineTo(padding, height - padding);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    // Draw the line itself
    ctx.beginPath();
    validData.forEach((point, i) => {
      const x = padding + (i / (validData.length - 1)) * (width - padding * 2);
      const y = height - padding - ((point.value - min) / range) * (height - padding * 2);
      if (i === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    });
    ctx.strokeStyle = (values[values.length - 1] ?? 0) >= (values[0] ?? 0) ? "#22c55e" : "#ef4444";
    ctx.lineWidth = 2;
    ctx.stroke();
  }, [data]);

  useEffect(() => { draw(); }, [draw]);
  useResizeRedraw(canvasRef, draw);

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label="S&P 500 sparkline chart"
      className={cn("w-full h-full", className)}
      style={{ width: "100%", height: "100%" }}
    />
  );
}

// ===========================
// Full S&P 500 Chart with MA20
// ===========================
export function SPYChart({
  data,
  className,
  height = 300,
}: {
  data: ChartDataPoint[];
  className?: string;
  height?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const draw = useCallback(() => {
    if (!canvasRef.current || !data || data.length === 0) return;

    // Filter out invalid data points
    const validData = data.filter(d => d && typeof d.value === 'number' && isFinite(d.value));
    if (validData.length === 0) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Set up canvas for high DPI
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const width = rect.width;
    const chartHeight = rect.height;
    const paddingLeft = 60;
    const paddingRight = 20;
    const paddingTop = 20;
    const paddingBottom = 40;
    const chartWidth = width - paddingLeft - paddingRight;
    const drawHeight = chartHeight - paddingTop - paddingBottom;

    // Calculate min/max with validation
    const allValues = validData.flatMap((d) => {
      const vals = [d.value];
      if (d.ma20 !== undefined && isFinite(d.ma20)) vals.push(d.ma20);
      return vals;
    }).filter(v => isFinite(v));

    if (allValues.length === 0) return;

    const min = Math.min(...allValues) * 0.99;
    const max = Math.max(...allValues) * 1.01;
    const range = max - min || 1;

    // Clear canvas
    ctx.clearRect(0, 0, width, chartHeight);

    // Draw grid lines
    ctx.strokeStyle = "rgba(128, 128, 128, 0.1)";
    ctx.lineWidth = 1;
    const gridLines = 5;
    for (let i = 0; i <= gridLines; i++) {
      const y = paddingTop + (i / gridLines) * drawHeight;
      ctx.beginPath();
      ctx.moveTo(paddingLeft, y);
      ctx.lineTo(width - paddingRight, y);
      ctx.stroke();

      // Y-axis labels
      const value = max - (i / gridLines) * range;
      ctx.fillStyle = "rgba(128, 128, 128, 0.7)";
      ctx.font = "11px system-ui";
      ctx.textAlign = "right";
      ctx.fillText(value.toFixed(0), paddingLeft - 8, y + 4);
    }

    // Draw gradient fill for main line
    const gradient = ctx.createLinearGradient(0, paddingTop, 0, chartHeight - paddingBottom);
    gradient.addColorStop(0, "rgba(59, 130, 246, 0.2)");
    gradient.addColorStop(1, "rgba(59, 130, 246, 0)");

    // Draw filled area
    ctx.beginPath();
    validData.forEach((point, i) => {
      const x = paddingLeft + (i / (validData.length - 1)) * chartWidth;
      const y = paddingTop + ((max - point.value) / range) * drawHeight;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.lineTo(paddingLeft + chartWidth, chartHeight - paddingBottom);
    ctx.lineTo(paddingLeft, chartHeight - paddingBottom);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    // Draw main price line
    ctx.beginPath();
    validData.forEach((point, i) => {
      const x = paddingLeft + (i / (validData.length - 1)) * chartWidth;
      const y = paddingTop + ((max - point.value) / range) * drawHeight;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = "#3b82f6";
    ctx.lineWidth = 2;
    ctx.stroke();

    // Draw MA20 line if available
    const ma20Data = validData.filter((d) => d.ma20 !== undefined && isFinite(d.ma20));
    if (ma20Data.length > 0) {
      ctx.beginPath();
      let started = false;
      validData.forEach((point, i) => {
        if (point.ma20 === undefined || !isFinite(point.ma20)) return;
        const x = paddingLeft + (i / (validData.length - 1)) * chartWidth;
        const y = paddingTop + ((max - point.ma20) / range) * drawHeight;
        if (!started) {
          ctx.moveTo(x, y);
          started = true;
        } else {
          ctx.lineTo(x, y);
        }
      });
      ctx.strokeStyle = "#f97316";
      ctx.lineWidth = 1.5;
      ctx.setLineDash([4, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Draw X-axis labels (dates)
    const dateStep = Math.floor(validData.length / 5);
    ctx.fillStyle = "rgba(128, 128, 128, 0.7)";
    ctx.font = "10px system-ui";
    ctx.textAlign = "center";
    validData.forEach((point, i) => {
      if (i % dateStep === 0 || i === validData.length - 1) {
        const x = paddingLeft + (i / (validData.length - 1)) * chartWidth;
        const date = new Date(point.date);
        ctx.fillText(date.toLocaleDateString("en-US", { month: "short", day: "numeric" }), x, chartHeight - 10);
      }
    });

    // Legend
    ctx.fillStyle = "#3b82f6";
    ctx.fillRect(paddingLeft, 5, 12, 3);
    ctx.fillStyle = "rgba(128, 128, 128, 0.8)";
    ctx.font = "10px system-ui";
    ctx.textAlign = "left";
    ctx.fillText("SPY", paddingLeft + 16, 10);

    if (ma20Data.length > 0) {
      ctx.fillStyle = "#f97316";
      ctx.fillRect(paddingLeft + 50, 5, 12, 3);
      ctx.fillStyle = "rgba(128, 128, 128, 0.8)";
      ctx.fillText("20-day MA", paddingLeft + 66, 10);
    }
  }, [data]);

  useEffect(() => { draw(); }, [draw]);
  useResizeRedraw(canvasRef, draw);

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label="S&P 500 price chart with 20-day moving average"
      className={cn("w-full", className)}
      style={{ width: "100%", height: `${height}px` }}
    />
  );
}

// ===========================
// Sector Performance Bar Chart
// ===========================
export function SectorBarChart({
  data,
  className,
  height = 300,
}: {
  data: SectorData[];
  className?: string;
  height?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const draw = useCallback(() => {
    if (!canvasRef.current || !data || data.length === 0) return;

    // Filter out invalid data points
    const validData = data.filter(d => d && d.name && typeof d.value === 'number' && isFinite(d.value));
    if (validData.length === 0) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Sort data by value
    const sortedData = [...validData].sort((a, b) => b.value - a.value);

    // Set up canvas for high DPI
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const width = rect.width;
    const chartHeight = rect.height;
    const paddingRight = 65; // room for value column
    const paddingTop = 10;
    const paddingBottom = 10;

    // Measure longest sector label to compute dynamic left padding
    ctx.font = "11px system-ui";
    const maxLabelWidth = Math.max(
      ...sortedData.map((d) => ctx.measureText(d.name).width),
    );
    const paddingLeft = Math.min(Math.max(maxLabelWidth + 16, 80), 140);
    const chartWidth = width - paddingLeft - paddingRight;

    // Calculate max absolute value for scaling (prevent division by zero)
    const maxAbs = Math.max(...sortedData.map((d) => Math.abs(d.value))) || 1;
    const barHeight = (chartHeight - paddingTop - paddingBottom) / sortedData.length - 4;

    // Clear canvas
    ctx.clearRect(0, 0, width, chartHeight);

    // Draw center line (0)
    const zeroX = paddingLeft + chartWidth / 2;
    ctx.strokeStyle = "rgba(128, 128, 128, 0.3)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(zeroX, paddingTop);
    ctx.lineTo(zeroX, chartHeight - paddingBottom);
    ctx.stroke();

    // Draw bars
    sortedData.forEach((item, i) => {
      const y = paddingTop + i * (barHeight + 4);
      const barWidth = (item.value / maxAbs) * (chartWidth / 2);

      // Skip if barWidth is not finite
      if (!isFinite(barWidth)) return;

      // Draw bar
      if (item.value >= 0) {
        const gradient = ctx.createLinearGradient(zeroX, 0, zeroX + barWidth, 0);
        gradient.addColorStop(0, "rgba(34, 197, 94, 0.8)");
        gradient.addColorStop(1, "rgba(34, 197, 94, 0.5)");
        ctx.fillStyle = gradient;
        ctx.fillRect(zeroX, y, barWidth, barHeight);
      } else {
        const gradient = ctx.createLinearGradient(zeroX + barWidth, 0, zeroX, 0);
        gradient.addColorStop(0, "rgba(239, 68, 68, 0.5)");
        gradient.addColorStop(1, "rgba(239, 68, 68, 0.8)");
        ctx.fillStyle = gradient;
        ctx.fillRect(zeroX + barWidth, y, -barWidth, barHeight);
      }

      // Draw label (with smart truncation for long names)
      ctx.fillStyle = "rgba(128, 128, 128, 0.9)";
      ctx.font = "11px system-ui";
      ctx.textAlign = "right";
      const maxLabelWidth = paddingLeft - 12;
      let label = item.name;
      if (ctx.measureText(label).width > maxLabelWidth) {
        while (label.length > 3 && ctx.measureText(label + "…").width > maxLabelWidth) {
          label = label.slice(0, -1);
        }
        label += "…";
      }
      ctx.fillText(label, paddingLeft - 8, y + barHeight / 2 + 4);

      // Draw value — always right-aligned in a consistent column
      const valueText = `${(item.value ?? 0) >= 0 ? "+" : ""}${(item.value ?? 0).toFixed(2)}%`;
      ctx.fillStyle = item.value >= 0 ? "#22c55e" : "#ef4444";
      ctx.font = "bold 11px system-ui";
      ctx.textAlign = "right";
      ctx.fillText(valueText, width - 8, y + barHeight / 2 + 4);
    });
  }, [data]);

  useEffect(() => { draw(); }, [draw]);
  useResizeRedraw(canvasRef, draw);

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label="Sector performance bar chart"
      className={cn("w-full", className)}
      style={{ width: "100%", height: `${height}px` }}
    />
  );
}

// ===========================
// Simple Line Chart
// ===========================
export function SimpleLineChart({
  data,
  color = "#3b82f6",
  className,
  height = 100,
}: {
  data: number[];
  color?: string;
  className?: string;
  height?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const draw = useCallback(() => {
    if (!canvasRef.current || !data || data.length === 0) return;

    // Filter out invalid values
    const validData = data.filter(v => typeof v === 'number' && isFinite(v));
    if (validData.length === 0) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Set up canvas for high DPI
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const width = rect.width;
    const chartHeight = rect.height;
    const padding = 2;

    const min = Math.min(...validData);
    const max = Math.max(...validData);
    const range = max - min || 1;

    // Clear canvas
    ctx.clearRect(0, 0, width, chartHeight);

    // Draw gradient fill
    const gradient = ctx.createLinearGradient(0, 0, 0, chartHeight);
    gradient.addColorStop(0, `${color}33`);
    gradient.addColorStop(1, `${color}00`);

    // Draw filled area
    ctx.beginPath();
    validData.forEach((value, i) => {
      const x = padding + (i / (validData.length - 1)) * (width - padding * 2);
      const y = chartHeight - padding - ((value - min) / range) * (chartHeight - padding * 2);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.lineTo(width - padding, chartHeight - padding);
    ctx.lineTo(padding, chartHeight - padding);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    // Draw line
    ctx.beginPath();
    validData.forEach((value, i) => {
      const x = padding + (i / (validData.length - 1)) * (width - padding * 2);
      const y = chartHeight - padding - ((value - min) / range) * (chartHeight - padding * 2);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }, [data, color]);

  useEffect(() => { draw(); }, [draw]);
  useResizeRedraw(canvasRef, draw);

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label="Line chart"
      className={cn("w-full", className)}
      style={{ width: "100%", height: `${height}px` }}
    />
  );
}

// ===========================
// Donut Chart for Portfolio Allocation
// ===========================
export function DonutChart({
  data,
  className,
  size = 200,
}: {
  data: { name: string; value: number; color: string }[];
  className?: string;
  size?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const draw = useCallback(() => {
    if (!canvasRef.current || !data || data.length === 0) return;

    // Filter out invalid data
    const validData = data.filter(d => d && typeof d.value === 'number' && isFinite(d.value) && d.value >= 0);
    if (validData.length === 0) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Set up canvas for high DPI
    const dpr = window.devicePixelRatio || 1;
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);

    const centerX = size / 2;
    const centerY = size / 2;
    const outerRadius = size / 2 - 10;
    const innerRadius = outerRadius * 0.6;

    // Calculate total
    const total = validData.reduce((sum, item) => sum + item.value, 0);
    if (total === 0) return;

    // Clear canvas
    ctx.clearRect(0, 0, size, size);

    // Draw segments
    let currentAngle = -Math.PI / 2;
    validData.forEach((item) => {
      const sliceAngle = (item.value / total) * 2 * Math.PI;
      if (!isFinite(sliceAngle)) return;

      ctx.beginPath();
      ctx.arc(centerX, centerY, outerRadius, currentAngle, currentAngle + sliceAngle);
      ctx.arc(centerX, centerY, innerRadius, currentAngle + sliceAngle, currentAngle, true);
      ctx.closePath();
      ctx.fillStyle = item.color;
      ctx.fill();

      currentAngle += sliceAngle;
    });

    // Draw center text
    ctx.fillStyle = "rgba(128, 128, 128, 0.9)";
    ctx.font = "bold 20px system-ui";
    ctx.textAlign = "center";
    ctx.fillText(`$${(total / 1000).toFixed(0)}K`, centerX, centerY + 6);
  }, [data, size]);

  useEffect(() => { draw(); }, [draw]);
  useResizeRedraw(canvasRef, draw);

  return (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label="Portfolio allocation donut chart"
      className={className}
      style={{ width: `${size}px`, height: `${size}px` }}
    />
  );
}
