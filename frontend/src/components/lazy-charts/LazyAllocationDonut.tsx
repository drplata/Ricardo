"use client";

import dynamic from "next/dynamic";

export const LazyAllocationDonut = dynamic(
  () =>
    import("@/components/lazy-charts/AllocationDonut").then((m) => ({
      default: m.AllocationDonut,
    })),
  { ssr: false }
);
