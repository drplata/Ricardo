/**
 * Tests for candlestick pattern detection.
 *
 * Phase K.1.3
 */
import { detectPatterns } from "../pattern-detection";
import type { OHLCVBar } from "../types";

function makeBar(
  date: string,
  open: number,
  high: number,
  low: number,
  close: number,
  volume = 1000,
): OHLCVBar {
  return { date, open, high, low, close, volume };
}

describe("detectPatterns", () => {
  it("returns empty array for insufficient data", () => {
    const bars = [makeBar("2025-01-01", 100, 105, 95, 102)];
    expect(detectPatterns(bars)).toEqual([]);
  });

  it("detects Doji pattern", () => {
    const bars = [
      makeBar("2025-01-01", 100, 105, 95, 102),
      makeBar("2025-01-02", 105, 110, 100, 103),
      makeBar("2025-01-03", 102, 108, 96, 101),
      makeBar("2025-01-04", 101, 107, 95, 100),
      makeBar("2025-01-05", 100, 110, 90, 100.1), // body < 1% of range — Doji
    ];
    const patterns = detectPatterns(bars);
    const dojis = patterns.filter((p) => p.name === "Doji");
    expect(dojis.length).toBeGreaterThanOrEqual(1);
    expect(dojis[0]!.type).toBe("neutral");
  });

  it("detects Hammer pattern", () => {
    // isHammer: lowerShadow > body*2 && upperShadow < body*0.5
    // Need prior down candle
    const bars = [
      makeBar("2025-01-01", 110, 115, 105, 108),
      makeBar("2025-01-02", 108, 110, 100, 102),
      makeBar("2025-01-03", 102, 104, 95, 97),
      makeBar("2025-01-04", 97, 98, 90, 93),     // down candle (prev: close < open)
      // Hammer: open=92, close=93 (body=1), low=80 (ls=12 > 1*2), high=93.2 (us=0.2 < 1*0.5)
      makeBar("2025-01-05", 92, 93.2, 80, 93),
    ];
    const patterns = detectPatterns(bars);
    const hammers = patterns.filter((p) => p.name === "Hammer");
    expect(hammers.length).toBeGreaterThanOrEqual(1);
    expect(hammers[0]!.type).toBe("bullish");
  });

  it("detects Bullish Engulfing", () => {
    const bars = [
      makeBar("2025-01-01", 105, 108, 100, 103),
      makeBar("2025-01-02", 103, 106, 100, 101),
      makeBar("2025-01-03", 101, 103, 98, 99),
      makeBar("2025-01-04", 100, 101, 97, 98),   // small red (close < open)
      makeBar("2025-01-05", 97, 105, 96, 104),   // big green engulfs previous
    ];
    const patterns = detectPatterns(bars);
    const engulfing = patterns.filter((p) => p.name === "Bullish Engulfing");
    expect(engulfing.length).toBeGreaterThanOrEqual(1);
    expect(engulfing[0]!.type).toBe("bullish");
  });

  it("detects Bearish Engulfing", () => {
    const bars = [
      makeBar("2025-01-01", 95, 100, 90, 97),
      makeBar("2025-01-02", 97, 102, 96, 100),
      makeBar("2025-01-03", 100, 104, 99, 103),
      makeBar("2025-01-04", 100, 103, 99, 102),  // small green
      makeBar("2025-01-05", 103, 104, 95, 96),   // big red engulfs
    ];
    const patterns = detectPatterns(bars);
    const engulfing = patterns.filter((p) => p.name === "Bearish Engulfing");
    expect(engulfing.length).toBeGreaterThanOrEqual(1);
    expect(engulfing[0]!.type).toBe("bearish");
  });

  it("detects Three White Soldiers", () => {
    const bars = [
      makeBar("2025-01-01", 85, 90, 80, 83),     // dummy
      makeBar("2025-01-02", 82, 85, 80, 81),     // dummy
      makeBar("2025-01-03", 90, 95, 89, 94),     // up 1
      makeBar("2025-01-04", 93, 100, 92, 99),    // up 2: open > prev open, close > prev close
      makeBar("2025-01-05", 98, 106, 97, 105),   // up 3: open > prev open, close > prev close
    ];
    const patterns = detectPatterns(bars);
    const soldiers = patterns.filter((p) => p.name === "Three White Soldiers");
    expect(soldiers.length).toBeGreaterThanOrEqual(1);
    expect(soldiers[0]!.type).toBe("bullish");
  });

  it("detects Three Black Crows", () => {
    const bars = [
      makeBar("2025-01-01", 100, 110, 95, 108), // dummy
      makeBar("2025-01-02", 108, 112, 105, 110), // dummy
      makeBar("2025-01-03", 108, 109, 100, 101), // down 1
      makeBar("2025-01-04", 101, 102, 93, 94),   // down 2: open < prev open, close < prev close
      makeBar("2025-01-05", 94, 95, 85, 86),     // down 3: open < prev open, close < prev close
    ];
    const patterns = detectPatterns(bars);
    const crows = patterns.filter((p) => p.name === "Three Black Crows");
    expect(crows.length).toBeGreaterThanOrEqual(1);
    expect(crows[0]!.type).toBe("bearish");
  });

  it("assigns confidence values to all patterns", () => {
    const bars = Array.from({ length: 20 }, (_, i) =>
      makeBar(`2025-01-${String(i + 1).padStart(2, "0")}`, 100 + i, 105 + i, 95 + i, 100 + i + (i % 2 === 0 ? 2 : -2)),
    );
    const patterns = detectPatterns(bars);
    for (const p of patterns) {
      expect(p.confidence).toBeGreaterThan(0);
      expect(p.confidence).toBeLessThanOrEqual(1);
    }
  });
});
