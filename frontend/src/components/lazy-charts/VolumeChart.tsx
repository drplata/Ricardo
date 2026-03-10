"use client";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import type { ChartDataPoint } from "./types";

interface BarShapeProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  payload?: Record<string, number>;
  fill?: string;
  index?: number;
}

export interface VolumeChartProps {
  chartData: ChartDataPoint[];
  label: string;
}

export function VolumeChart({ chartData, label }: VolumeChartProps) {
  return (
    <div className="bg-card border rounded-xl px-4 pt-3 pb-2">
      <h3 className="text-xs font-semibold text-muted-foreground mb-1 tracking-wide uppercase">
        {label}
      </h3>
      <ResponsiveContainer width="100%" height={80}>
        <BarChart data={chartData} margin={{ top: 0, right: 10, left: 0, bottom: 0 }}>
          <XAxis dataKey="date" tick={false} axisLine={false} tickLine={false} />
          <YAxis
            tick={{ fontSize: 9, fill: "hsl(var(--muted-foreground))" }}
            tickFormatter={(v) =>
              v >= 1e6 ? `${(v / 1e6).toFixed(0)}M` : `${(v / 1e3).toFixed(0)}K`
            }
            orientation="right"
            axisLine={false}
            tickLine={false}
            width={50}
          />
          <Tooltip
            contentStyle={{
              background: "hsl(var(--card))",
              border: "1px solid hsl(var(--border))",
              borderRadius: 8,
              fontSize: 11,
            }}
            formatter={(value: number) => [(value ?? 0).toLocaleString(), "Volume"]}
            labelFormatter={(l) => `${l}`}
            cursor={{ fill: "hsl(var(--muted-foreground))", opacity: 0.08 }}
          />
          <Bar
            dataKey="volume"
            radius={[1, 1, 0, 0]}
            isAnimationActive={false}
            shape={(rawProps: unknown) => {
              const props = rawProps as BarShapeProps;
              const { x, y, width, height, payload } = props;
              const isUp = (payload?.close ?? 0) >= (payload?.open ?? 0);
              return (
                <rect
                  x={x}
                  y={y}
                  width={width}
                  height={height}
                  rx={1}
                  fill={isUp ? "rgba(34,197,94,0.45)" : "rgba(239,68,68,0.45)"}
                />
              );
            }}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
