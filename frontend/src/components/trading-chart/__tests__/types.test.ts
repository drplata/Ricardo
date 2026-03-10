/**
 * Tests for trading-chart types and constants.
 *
 * Phase K
 */
import {
  TIMEFRAMES,
  CHART_TYPES,
  INDICATOR_DEFS,
  DRAWING_TOOLS,
} from "../types";

describe("TIMEFRAMES", () => {
  it("has expected timeframe values", () => {
    const values = TIMEFRAMES.map((tf) => tf.value);
    expect(values).toContain("1D");
    expect(values).toContain("1W");
    expect(values).toContain("1M");
    expect(values).toContain("1hour");
    expect(values).toContain("5min");
  });

  it("each timeframe has a label", () => {
    for (const tf of TIMEFRAMES) {
      expect(tf.label).toBeTruthy();
      expect(typeof tf.label).toBe("string");
    }
  });
});

describe("CHART_TYPES", () => {
  it("includes candlestick and heikin_ashi", () => {
    const types = CHART_TYPES.map((ct) => ct.value);
    expect(types).toContain("candlestick");
    expect(types).toContain("heikin_ashi");
    expect(types).toContain("line");
    expect(types).toContain("area");
  });

  it("each type has label and icon", () => {
    for (const ct of CHART_TYPES) {
      expect(ct.label).toBeTruthy();
      expect(ct.icon).toBeTruthy();
    }
  });
});

describe("INDICATOR_DEFS", () => {
  it("has at least 14 indicators (all backend + ichimoku)", () => {
    expect(INDICATOR_DEFS.length).toBeGreaterThanOrEqual(15);
  });

  it("includes ichimoku with correct params", () => {
    const ichimoku = INDICATOR_DEFS.find((d) => d.key === "ichimoku");
    expect(ichimoku).toBeDefined();
    expect(ichimoku!.overlay).toBe(true);
    expect(ichimoku!.params).toHaveLength(3);
    const paramNames = ichimoku!.params.map((p) => p.name);
    expect(paramNames).toContain("tenkan");
    expect(paramNames).toContain("kijun");
    expect(paramNames).toContain("senkou_b");
  });

  it("each indicator has key, name, category, and color", () => {
    for (const ind of INDICATOR_DEFS) {
      expect(ind.key).toBeTruthy();
      expect(ind.name).toBeTruthy();
      expect(["trend", "momentum", "volatility", "volume"]).toContain(ind.category);
      expect(ind.color).toMatch(/^#[0-9a-fA-F]{6}$/);
    }
  });

  it("each param has name, default, min, max, step", () => {
    for (const ind of INDICATOR_DEFS) {
      for (const param of ind.params) {
        expect(param.name).toBeTruthy();
        expect(typeof param.default).toBe("number");
        expect(typeof param.min).toBe("number");
        expect(typeof param.max).toBe("number");
        expect(typeof param.step).toBe("number");
        expect(param.min).toBeLessThanOrEqual(param.default);
        expect(param.max).toBeGreaterThanOrEqual(param.default);
      }
    }
  });

  it("overlay indicators include SMA, EMA, Bollinger, VWAP, Ichimoku", () => {
    const overlayKeys = INDICATOR_DEFS.filter((d) => d.overlay).map((d) => d.key);
    expect(overlayKeys).toContain("sma");
    expect(overlayKeys).toContain("ema");
    expect(overlayKeys).toContain("bollinger");
    expect(overlayKeys).toContain("vwap");
    expect(overlayKeys).toContain("ichimoku");
  });

  it("non-overlay indicators include RSI, MACD, Stochastic", () => {
    const subKeys = INDICATOR_DEFS.filter((d) => !d.overlay).map((d) => d.key);
    expect(subKeys).toContain("rsi");
    expect(subKeys).toContain("macd");
    expect(subKeys).toContain("stochastic");
  });
});

describe("DRAWING_TOOLS", () => {
  it("has at least 7 drawing tools", () => {
    expect(DRAWING_TOOLS.length).toBeGreaterThanOrEqual(7);
  });

  it("includes crosshair, trendline, fibonacci", () => {
    const types = DRAWING_TOOLS.map((d) => d.type);
    expect(types).toContain("crosshair");
    expect(types).toContain("trendline");
    expect(types).toContain("fibonacci");
    expect(types).toContain("horizontal");
  });

  it("each tool has type, label, and icon", () => {
    for (const tool of DRAWING_TOOLS) {
      expect(tool.type).toBeTruthy();
      expect(tool.label).toBeTruthy();
      expect(tool.icon).toBeTruthy();
    }
  });
});
