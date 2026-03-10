"use client";

import dynamic from "next/dynamic";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { ChartModeToggle } from "@/contexts/ChartModeContext";
import type { OHLCDataPoint } from "../types";

const DynamicFallback = () => (
  <div className="p-4 text-center text-sm text-muted-foreground">
    Component unavailable — try refreshing the page.
  </div>
);
const EntryExitZones = dynamic(
  () => import("@/components/charts/EntryExitZones").catch(() => ({ default: DynamicFallback })),
  { ssr: false },
);
const CompanyDescription = dynamic(
  () => import("@/components/CompanyDescription").catch(() => ({ default: DynamicFallback })),
  { ssr: false },
);

interface ChartTabProps {
  symbol: string;
  history: OHLCDataPoint[];
}

/**
 * Price Chart tab — wraps ChartWrapper (Expert/Simple mode toggle),
 * entry/exit zone markers, and the AI company overview accordion.
 */
export function ChartTab({ symbol, history }: ChartTabProps) {
  const data = (history || []).map((d) => ({
    date: d.date ?? "",
    open: d.open,
    high: d.high,
    low: d.low,
    close: d.close,
    volume: d.volume,
  }));

  return (
    <div role="tabpanel" id="tabpanel-chart" aria-labelledby="tab-chart">
      <div className="mb-3 flex justify-end">
        <ChartModeToggle />
      </div>
      <ChartWrapper ticker={symbol} data={data} height={450} hideToggle />
      {symbol && (
        <div className="mt-4">
          <EntryExitZones ticker={symbol} />
        </div>
      )}
      {symbol && (
        <div className="mt-4">
          <CompanyDescription ticker={symbol} />
        </div>
      )}
    </div>
  );
}
