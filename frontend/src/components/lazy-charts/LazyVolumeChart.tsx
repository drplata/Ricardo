"use client";

import dynamic from "next/dynamic";

export const LazyVolumeChart = dynamic(
  () =>
    import("@/components/lazy-charts/VolumeChart").then((m) => ({
      default: m.VolumeChart,
    })),
  { ssr: false }
);
