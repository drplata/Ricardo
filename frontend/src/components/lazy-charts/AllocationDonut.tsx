"use client";

import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

const DEFAULT_COLORS = ["#3b82f6", "#a855f7", "#f59e0b", "#ec4899", "#6b7280"];

export interface AllocationDonutProps {
  data: { name: string; value: number }[];
  totalValue: number;
  formatCurrency: (v: number) => string;
  colors?: string[];
}

export function AllocationDonut({
  data,
  totalValue,
  formatCurrency,
  colors = DEFAULT_COLORS,
}: AllocationDonutProps) {
  return (
    <div className="flex flex-col sm:flex-row items-center gap-6">
      <div className="shrink-0" style={{ width: 200, height: 200 }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              innerRadius={50}
              outerRadius={80}
              paddingAngle={2}
            >
              {data.map((_, i) => (
                <Cell key={i} fill={colors[i % colors.length]} />
              ))}
            </Pie>
            <Tooltip formatter={(value: number) => formatCurrency(value)} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="space-y-2">
        {data.map((d, i) => (
          <div key={d.name} className="flex items-center gap-2 text-sm">
            <div
              className="w-3 h-3 rounded-full"
              style={{ backgroundColor: colors[i % colors.length] }}
            />
            <span className="text-muted-foreground">{d.name}</span>
            <span className="font-medium ml-auto">{formatCurrency(d.value)}</span>
            <span className="text-xs text-muted-foreground">
              ({totalValue > 0 ? ((d.value / totalValue) * 100).toFixed(1) : 0}%)
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
