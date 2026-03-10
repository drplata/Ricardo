"use client";

import {
  ComposedChart,
  Bar,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { cn } from "@/lib/utils";
import type {
  ActiveIndicator,
  Drawing,
  DetectedPattern,
  SRData,
  ChartDataPoint,
} from "./types";
import { CHART_COLORS } from "./types";

interface BarShapeProps {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  payload?: Record<string, number>;
  fill?: string;
  index?: number;
  background?: { y: number; height: number };
  domainMin?: number;
  domainMax?: number;
}

interface TooltipProps {
  active?: boolean;
  payload?: Array<{ payload?: Record<string, number | string> }>;
}

interface BarDataPoint {
  date?: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
  [key: string]: number | string | undefined;
}

/* ── Custom Candlestick Shape ── */
const CandlestickShape = (props: BarShapeProps) => {
  const { x: rawX, y, width: rawW, height, payload, background } = props;
  if (!payload || !background) return null;
  const x = rawX ?? 0;
  const width = rawW ?? 0;
  const { open, close, high, low } = payload;
  if (open == null || close == null || high == null || low == null) return null;

  const isUp = close >= open;
  const fill = isUp ? "#22c55e" : "#ef4444";

  const cellTop = background.y;
  const cellHeight = background.height;
  const domainMin = props.domainMin;
  const domainMax = props.domainMax;
  if (domainMin == null || domainMax == null) return null;

  const scaleY = (val: number) =>
    cellTop + cellHeight - ((val - domainMin) / (domainMax - domainMin)) * cellHeight;

  const yHigh = scaleY(high);
  const yLow = scaleY(low);
  const yOpen = scaleY(open);
  const yClose = scaleY(close);
  const bodyTop = Math.min(yOpen, yClose);
  const bodyH = Math.max(Math.abs(yOpen - yClose), 1);
  const cx = x + width / 2;
  const barW = Math.max(width * 0.85, 1);
  const barX = x + (width - barW) / 2;

  return (
    <g>
      <line x1={cx} y1={yHigh} x2={cx} y2={yLow} stroke={fill} strokeWidth={1} />
      <rect x={barX} y={bodyTop} width={barW} height={bodyH} fill={fill} rx={0.5} />
    </g>
  );
};

/* ── Custom Tooltip ── */
const CandlestickTooltip = ({ active, payload }: TooltipProps) => {
  if (!active || !payload?.[0]?.payload) return null;
  const d = payload[0].payload as BarDataPoint;
  const isUp = d.close >= d.open;
  const change = d.open ? ((d.close - d.open) / d.open * 100).toFixed(2) : "0.00";
  return (
    <div className="bg-card/95 backdrop-blur-sm border border-border rounded-lg px-3 py-2.5 shadow-lg text-xs min-w-[160px]">
      <p className="text-muted-foreground mb-1.5 font-medium">{d.date}</p>
      <div className="grid grid-cols-2 gap-x-4 gap-y-0.5">
        <span className="text-muted-foreground">Open</span>
        <span className="text-right font-mono font-medium">${d.open?.toFixed(2)}</span>
        <span className="text-muted-foreground">High</span>
        <span className="text-right font-mono font-medium">${d.high?.toFixed(2)}</span>
        <span className="text-muted-foreground">Low</span>
        <span className="text-right font-mono font-medium">${d.low?.toFixed(2)}</span>
        <span className="text-muted-foreground">Close</span>
        <span className={cn("text-right font-mono font-semibold", isUp ? "text-green-500" : "text-red-500")}>
          ${d.close?.toFixed(2)}
        </span>
      </div>
      <div className={cn("mt-1.5 pt-1.5 border-t border-border/50 text-center font-semibold", isUp ? "text-green-500" : "text-red-500")}>
        {isUp ? "+" : ""}{change}%
      </div>
    </div>
  );
};

/* ── Props ── */
export interface CandlestickChartProps {
  chartData: ChartDataPoint[];
  yDomain: [number, number] | ["auto", "auto"];
  activeIndicators: ActiveIndicator[];
  srData?: SRData | null;
  drawings: Drawing[];
  bars: BarDataPoint[];
  showPatterns: boolean;
  detectedPatterns: DetectedPattern[];
  timeframe: string;
  formatCurrency: (v: number) => string;
}

/* ── Component ── */
export function CandlestickChart({
  chartData,
  yDomain,
  activeIndicators,
  srData,
  drawings,
  bars,
  showPatterns,
  detectedPatterns,
  timeframe,
  formatCurrency,
}: CandlestickChartProps) {
  return (
    <>
      <ResponsiveContainer width="100%" height={450}>
        <ComposedChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.4} vertical={false} />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
            tickFormatter={(v) => {
              if (typeof v !== "string") return v;
              if (["1min","5min","15min","1hour","4hour"].includes(timeframe)) {
                return v.includes(" ") ? v.split(" ")[1]?.slice(0,5) || v.slice(5) : v.slice(5);
              }
              return v.slice(5);
            }}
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
            tickCount={8}
            allowDecimals
          />
          <Tooltip content={<CandlestickTooltip />} cursor={{ stroke: "hsl(var(--muted-foreground))", strokeWidth: 1, strokeDasharray: "4 4", opacity: 0.4 }} />

          <Bar
            dataKey="open"
            shape={(props: unknown) => (
              <CandlestickShape {...(props as BarShapeProps)} domainMin={typeof yDomain[0] === "number" ? yDomain[0] : undefined} domainMax={typeof yDomain[1] === "number" ? yDomain[1] : undefined} />
            )}
            isAnimationActive={false}
            background={{ fill: "transparent" }}
          />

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
            <ReferenceLine key={r.label} y={r.price} stroke="#ef4444" strokeDasharray="6 3" strokeWidth={1} label={{ value: `${r.label} $${(r.price ?? 0).toFixed(2)}`, fill: "#ef4444", fontSize: 10, position: "insideTopRight" }} />
          ))}
          {srData?.support_levels?.map((s) => (
            <ReferenceLine key={s.label} y={s.price} stroke="#22c55e" strokeDasharray="6 3" strokeWidth={1} label={{ value: `${s.label} $${(s.price ?? 0).toFixed(2)}`, fill: "#22c55e", fontSize: 10, position: "insideBottomRight" }} />
          ))}

          {/* Drawing horizontal lines */}
          {drawings.filter((d) => d.type === "horizontal").map((d) => (
            <ReferenceLine key={d.id} y={d.points[0]!} stroke={d.color} strokeDasharray="8 4" strokeWidth={1.5} label={{ value: formatCurrency(d.points[0]!), fill: d.color, fontSize: 10, position: "right" }} />
          ))}
        </ComposedChart>
      </ResponsiveContainer>

      {/* SVG Overlay for trendlines, fibonacci, patterns */}
      {(drawings.some((d) => d.type !== "horizontal") || (showPatterns && detectedPatterns.length > 0)) && (
        <svg className="absolute inset-0 pointer-events-none" style={{ top: 10, left: 0, right: 10, bottom: 0 }}>
          {drawings.filter((d) => d.type === "trendline").map((d) => {
            const [x1Idx, , x2Idx] = d.points as [number, number, number, number];
            const totalBars = bars.length || 1;
            const x1Pct = ((x1Idx / totalBars) * 100);
            const x2Pct = ((x2Idx / totalBars) * 100);
            const prices = bars.map((b: BarDataPoint) => [b.high, b.low]).flat();
            const minP = Math.min(...prices);
            const maxP = Math.max(...prices);
            const y1Pct = 100 - ((d.points[1]! - minP) / (maxP - minP)) * 100;
            const y2Pct = 100 - ((d.points[3]! - minP) / (maxP - minP)) * 100;
            return (
              <line key={d.id}
                x1={`${x1Pct}%`} y1={`${y1Pct}%`}
                x2={`${x2Pct}%`} y2={`${y2Pct}%`}
                stroke={d.color} strokeWidth={2} strokeDasharray="6 3"
              />
            );
          })}
          {drawings.filter((d) => d.type === "fibonacci").map((d) => {
            const prices = bars.map((b: BarDataPoint) => [b.high, b.low]).flat();
            const minP = Math.min(...prices);
            const maxP = Math.max(...prices);
            const pRange = maxP - minP;
            const [, y1, , y2] = d.points as [number, number, number, number];
            const fibHigh = Math.max(y1, y2);
            const fibLow = Math.min(y1, y2);
            const fibRange = fibHigh - fibLow;
            return [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1].map((level) => {
              const price = fibHigh - level * fibRange;
              const yPct = 100 - ((price - minP) / pRange) * 100;
              return (
                <g key={`${d.id}_${level}`}>
                  <line x1="5%" y1={`${yPct}%`} x2="95%" y2={`${yPct}%`} stroke={d.color} strokeWidth={1} strokeDasharray="4 4" opacity={0.7} />
                  <text x="96%" y={`${yPct}%`} fill={d.color} fontSize={9} dominantBaseline="middle">{(level * 100).toFixed(1)}%</text>
                </g>
              );
            });
          })}
          {showPatterns && detectedPatterns.map((p, pi) => {
            const totalBars = bars.length || 1;
            const xPct = ((p.endIdx / totalBars) * 100);
            const color = p.type === "bullish" ? "#22c55e" : p.type === "bearish" ? "#ef4444" : "#f59e0b";
            return (
              <g key={pi}>
                <circle cx={`${xPct}%`} cy="8%" r={4} fill={color} />
                <text x={`${xPct}%`} y="5%" textAnchor="middle" fill={color} fontSize={8} fontWeight="bold">{p.name}</text>
              </g>
            );
          })}
        </svg>
      )}
    </>
  );
}
