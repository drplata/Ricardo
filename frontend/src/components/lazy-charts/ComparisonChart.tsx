"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import type { ChartDataPoint } from "./types";
import { CHART_COLORS } from "./types";

export interface ComparisonChartProps {
  chartData: ChartDataPoint[];
  tickers: string[];
}

export function ComparisonChart({ chartData, tickers }: ComparisonChartProps) {
  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={chartData}>
        <CartesianGrid
          strokeDasharray="3 3"
          stroke="hsl(var(--border))"
          opacity={0.4}
          vertical={false}
        />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
          tickFormatter={(d: string) => d.slice(5)}
          axisLine={{ stroke: "hsl(var(--border))" }}
          tickLine={false}
          minTickGap={40}
        />
        <YAxis
          tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
          tickFormatter={(v: number) => `${v.toFixed(1)}%`}
          axisLine={false}
          tickLine={false}
          orientation="right"
          width={50}
        />
        <Tooltip
          contentStyle={{
            background: "hsl(var(--card))",
            border: "1px solid hsl(var(--border))",
            borderRadius: 8,
            fontSize: 12,
            boxShadow: "0 4px 20px rgba(0,0,0,0.12)",
          }}
          formatter={(val: number) => [`${val.toFixed(2)}%`]}
          cursor={{
            stroke: "hsl(var(--muted-foreground))",
            strokeWidth: 1,
            strokeDasharray: "4 4",
            opacity: 0.4,
          }}
        />
        <ReferenceLine
          y={0}
          stroke="hsl(var(--muted-foreground))"
          strokeDasharray="3 3"
          strokeWidth={0.8}
          opacity={0.5}
        />
        {tickers.map((tk, i) => (
          <Line
            key={tk}
            type="monotone"
            dataKey={tk}
            stroke={CHART_COLORS[i % CHART_COLORS.length]}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
