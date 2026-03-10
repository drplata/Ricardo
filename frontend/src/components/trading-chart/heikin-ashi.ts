/**
 * Heikin-Ashi candle transformation.
 *
 * Converts standard OHLCV bars into Heikin-Ashi bars that smooth out noise
 * and make trends easier to identify.
 *
 * Phase K.3.4
 */

import type { OHLCVBar } from "./types";

export interface HeikinAshiBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export function toHeikinAshi(bars: OHLCVBar[]): HeikinAshiBar[] {
  if (bars.length === 0) return [];

  const result: HeikinAshiBar[] = [];

  // First bar: HA open = (O + C) / 2, HA close = (O + H + L + C) / 4
  const first = bars[0]!;
  let prevHaOpen = (first.open + first.close) / 2;
  let prevHaClose = (first.open + first.high + first.low + first.close) / 4;

  result.push({
    date: first.date,
    open: round(prevHaOpen),
    high: Math.max(first.high, prevHaOpen, prevHaClose),
    low: Math.min(first.low, prevHaOpen, prevHaClose),
    close: round(prevHaClose),
    volume: first.volume,
  });

  for (let i = 1; i < bars.length; i++) {
    const bar = bars[i]!;
    const haClose = (bar.open + bar.high + bar.low + bar.close) / 4;
    const haOpen = (prevHaOpen + prevHaClose) / 2;
    const haHigh = Math.max(bar.high, haOpen, haClose);
    const haLow = Math.min(bar.low, haOpen, haClose);

    result.push({
      date: bar.date,
      open: round(haOpen),
      high: round(haHigh),
      low: round(haLow),
      close: round(haClose),
      volume: bar.volume,
    });

    prevHaOpen = haOpen;
    prevHaClose = haClose;
  }

  return result;
}

function round(v: number): number {
  return Math.round(v * 10000) / 10000;
}
