"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { Trash } from "@phosphor-icons/react";
import type { ActiveIndicator, ChartDataPoint } from "./types";
import { CHART_COLORS } from "./types";

export interface SubIndicatorChartProps {
  indicator: ActiveIndicator;
  chartData: ChartDataPoint[];
  onRemove: (key: string) => void;
}

export function SubIndicatorChart({
  indicator,
  chartData,
  onRemove,
}: SubIndicatorChartProps) {
  return (
    <div className="bg-card border rounded-xl px-4 pt-3 pb-2">
      <div className="flex items-center justify-between mb-1">
        <h3 className="text-xs font-semibold text-muted-foreground tracking-wide uppercase">
          {indicator.name}
        </h3>
        <button
          onClick={() => onRemove(indicator.key)}
          className="p-1.5 rounded-lg text-muted-foreground hover:text-red-500 hover:bg-red-500/10 transition"
        >
          <Trash size={14} />
        </button>
      </div>
      <ResponsiveContainer width="100%" height={100}>
        <LineChart data={chartData} margin={{ top: 4, right: 10, left: 0, bottom: 0 }}>
          <XAxis dataKey="date" tick={false} axisLine={false} tickLine={false} />
          <YAxis
            tick={{ fontSize: 9, fill: "hsl(var(--muted-foreground))" }}
            domain={["auto", "auto"]}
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
            cursor={{
              stroke: "hsl(var(--muted-foreground))",
              strokeWidth: 1,
              strokeDasharray: "4 4",
              opacity: 0.3,
            }}
          />
          {typeof indicator.data === "object" && !Array.isArray(indicator.data)
            ? Object.keys(indicator.data as Record<string, any>).map((subKey, si) => (
                <Line
                  key={subKey}
                  type="monotone"
                  dataKey={`${indicator.key}_${subKey}`}
                  stroke={CHART_COLORS[si % CHART_COLORS.length]}
                  strokeWidth={1.5}
                  dot={false}
                  isAnimationActive={false}
                />
              ))
            : (
              <Line
                type="monotone"
                dataKey={indicator.key}
                stroke={indicator.color}
                strokeWidth={1.5}
                dot={false}
                isAnimationActive={false}
              />
            )}
          {indicator.key === "rsi" && (
            <>
              <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="3 3" strokeWidth={0.8} />
              <ReferenceLine y={30} stroke="#22c55e" strokeDasharray="3 3" strokeWidth={0.8} />
            </>
          )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
