"use client";

import {
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import type {
  ActiveIndicator,
  Drawing,
  SRData,
  ChartDataPoint,
} from "./types";
import { CHART_COLORS } from "./types";

export interface LineAreaChartProps {
  chartData: ChartDataPoint[];
  yDomain: [number, number] | ["auto", "auto"];
  chartType: "line" | "area";
  activeIndicators: ActiveIndicator[];
  srData?: SRData | null;
  drawings: Drawing[];
  formatCurrency: (v: number) => string;
}

export function LineAreaChart({
  chartData,
  yDomain,
  chartType,
  activeIndicators,
  srData,
  drawings,
  formatCurrency,
}: LineAreaChartProps) {
  return (
    <ResponsiveContainer width="100%" height={450}>
      <ComposedChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.4} vertical={false} />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
          tickFormatter={(v) => (typeof v === "string" ? v.slice(5) : v)}
          minTickGap={50}
          axisLine={{ stroke: "hsl(var(--border))" }}
          tickLine={false}
        />
        <YAxis
          domain={yDomain}
          tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
          tickFormatter={(v) => `$${v.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`}
          orientation="right"
          axisLine={false}
          tickLine={false}
          width={70}
        />
        <Tooltip
          contentStyle={{
            background: "hsl(var(--card))",
            border: "1px solid hsl(var(--border))",
            borderRadius: 8,
            fontSize: 12,
            boxShadow: "0 4px 20px rgba(0,0,0,0.12)",
          }}
          labelFormatter={(l) => `${l}`}
          formatter={(value: number, name: string) => {
            return [typeof value === "number" ? `$${value.toFixed(2)}` : value, name];
          }}
          cursor={{ stroke: "hsl(var(--muted-foreground))", strokeWidth: 1, strokeDasharray: "4 4", opacity: 0.4 }}
        />

        {chartType === "line" && (
          <Line type="monotone" dataKey="close" stroke="#3b82f6" strokeWidth={2} dot={false} />
        )}

        {chartType === "area" && (
          <Area type="monotone" dataKey="close" stroke="#3b82f6" fill="url(#areaGradient)" strokeWidth={2} dot={false} />
        )}
        {chartType === "area" && (
          <defs>
            <linearGradient id="areaGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3b82f6" stopOpacity={0.3} />
              <stop offset="100%" stopColor="#3b82f6" stopOpacity={0.02} />
            </linearGradient>
          </defs>
        )}

        {/* Overlay indicators */}
        {activeIndicators
          .filter((i) => i.overlay && i.data)
          .map((ind) => {
            if (typeof ind.data === "object" && !Array.isArray(ind.data)) {
              const obj = ind.data as Record<string, any>;
              return Object.keys(obj).map((subKey, si) => (
                <Line
                  key={`${ind.key}_${subKey}`}
                  type="monotone"
                  dataKey={`${ind.key}_${subKey}`}
                  stroke={CHART_COLORS[(CHART_COLORS.indexOf(ind.color) + si) % CHART_COLORS.length]}
                  strokeWidth={1.5}
                  dot={false}
                  strokeDasharray={subKey === "middle" ? undefined : "4 2"}
                  isAnimationActive={false}
                />
              ));
            }
            return (
              <Line
                key={ind.key}
                type="monotone"
                dataKey={ind.key}
                stroke={ind.color}
                strokeWidth={1.5}
                dot={false}
                isAnimationActive={false}
              />
            );
          })}

        {/* S/R Reference Lines */}
        {srData?.resistance_levels?.map((r) => (
          <ReferenceLine key={r.label} y={r.price} stroke="#ef4444" strokeDasharray="6 3" strokeWidth={1} label={{ value: `${r.label} $${r.price.toFixed(2)}`, fill: "#ef4444", fontSize: 10, position: "insideTopRight" }} />
        ))}
        {srData?.support_levels?.map((s) => (
          <ReferenceLine key={s.label} y={s.price} stroke="#22c55e" strokeDasharray="6 3" strokeWidth={1} label={{ value: `${s.label} $${s.price.toFixed(2)}`, fill: "#22c55e", fontSize: 10, position: "insideBottomRight" }} />
        ))}

        {/* Drawing horizontal lines */}
        {drawings.filter((d) => d.type === "horizontal").map((d) => (
          <ReferenceLine key={d.id} y={d.points[0]!} stroke={d.color} strokeDasharray="8 4" strokeWidth={1.5} label={{ value: formatCurrency(d.points[0]!), fill: d.color, fontSize: 10, position: "right" }} />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
  );
}
