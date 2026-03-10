/**
 * Tests for Heikin-Ashi transformation.
 *
 * Phase K.3.4
 */
import { toHeikinAshi } from "../heikin-ashi";
import type { OHLCVBar } from "../types";

const SAMPLE_BARS: OHLCVBar[] = [
  { date: "2025-01-01", open: 100, high: 110, low: 95, close: 105, volume: 1000 },
  { date: "2025-01-02", open: 106, high: 115, low: 100, close: 112, volume: 1200 },
  { date: "2025-01-03", open: 113, high: 120, low: 108, close: 118, volume: 1500 },
  { date: "2025-01-04", open: 118, high: 125, low: 110, close: 115, volume: 900 },
  { date: "2025-01-05", open: 114, high: 116, low: 105, close: 108, volume: 1100 },
];

describe("toHeikinAshi", () => {
  it("returns the same number of bars", () => {
    const ha = toHeikinAshi(SAMPLE_BARS);
    expect(ha).toHaveLength(SAMPLE_BARS.length);
  });

  it("returns empty array for empty input", () => {
    expect(toHeikinAshi([])).toEqual([]);
  });

  it("computes first bar correctly", () => {
    const ha = toHeikinAshi(SAMPLE_BARS);
    const first = ha[0]!;
    // HA close = (O+H+L+C)/4 = (100+110+95+105)/4 = 102.5
    expect(first.close).toBeCloseTo(102.5);
    // HA open = (O+C)/2 = (100+105)/2 = 102.5
    expect(first.open).toBeCloseTo(102.5);
  });

  it("computes subsequent bars with previous HA values", () => {
    const ha = toHeikinAshi(SAMPLE_BARS);
    const first = ha[0]!;
    const second = ha[1]!;

    // HA Close[1] = (106+115+100+112)/4 = 108.25
    expect(second.close).toBeCloseTo(108.25);
    // HA Open[1] = (HAOpen[0] + HAClose[0]) / 2 = (102.5 + 102.5) / 2 = 102.5
    expect(second.open).toBeCloseTo(102.5);
  });

  it("HA high >= HA open and HA close", () => {
    const ha = toHeikinAshi(SAMPLE_BARS);
    for (const bar of ha) {
      expect(bar.high).toBeGreaterThanOrEqual(bar.open);
      expect(bar.high).toBeGreaterThanOrEqual(bar.close);
    }
  });

  it("HA low <= HA open and HA close", () => {
    const ha = toHeikinAshi(SAMPLE_BARS);
    for (const bar of ha) {
      expect(bar.low).toBeLessThanOrEqual(bar.open);
      expect(bar.low).toBeLessThanOrEqual(bar.close);
    }
  });

  it("preserves date and volume", () => {
    const ha = toHeikinAshi(SAMPLE_BARS);
    for (let i = 0; i < ha.length; i++) {
      expect(ha[i]!.date).toBe(SAMPLE_BARS[i]!.date);
      expect(ha[i]!.volume).toBe(SAMPLE_BARS[i]!.volume);
    }
  });
});
