"use client";

import dynamic from "next/dynamic";

export const LazySubIndicatorChart = dynamic(
  () =>
    import("@/components/lazy-charts/SubIndicatorChart").then((m) => ({
      default: m.SubIndicatorChart,
    })),
  { ssr: false }
);
