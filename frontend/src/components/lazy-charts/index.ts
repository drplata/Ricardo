/**
 * Lazy-loaded Recharts chart components.
 *
 * Recharts is ~200 KB gzipped and requires browser APIs (SVG measuring),
 * so we code-split every chart via next/dynamic with ssr:false.
 * Parent pages import only the thin dynamic wrapper — the actual recharts
 * bundle is fetched on first render of each chart type.
 */

export { LazyCandlestickChart } from "./LazyCandlestickChart";
export { LazyLineAreaChart } from "./LazyLineAreaChart";
export { LazyVolumeChart } from "./LazyVolumeChart";
export { LazySubIndicatorChart } from "./LazySubIndicatorChart";
export { LazyComparisonChart } from "./LazyComparisonChart";
export { LazyAllocationDonut } from "./LazyAllocationDonut";
