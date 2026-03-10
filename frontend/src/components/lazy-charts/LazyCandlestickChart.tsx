"use client";

import dynamic from "next/dynamic";
import { CircleNotch } from "@phosphor-icons/react";

const Fallback = () => (
  <div className="flex items-center justify-center h-[450px]">
    <CircleNotch size={28} className="animate-spin text-muted-foreground" />
  </div>
);

export const LazyCandlestickChart = dynamic(
  () =>
    import("@/components/lazy-charts/CandlestickChart").then((m) => ({
      default: m.CandlestickChart,
    })),
  { ssr: false, loading: Fallback }
);
