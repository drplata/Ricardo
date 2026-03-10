"use client";

import dynamic from "next/dynamic";
import { CircleNotch } from "@phosphor-icons/react";

const Fallback = () => (
  <div className="flex items-center justify-center h-[300px]">
    <CircleNotch size={24} className="animate-spin text-muted-foreground" />
  </div>
);

export const LazyComparisonChart = dynamic(
  () =>
    import("@/components/lazy-charts/ComparisonChart").then((m) => ({
      default: m.ComparisonChart,
    })),
  { ssr: false, loading: Fallback }
);
