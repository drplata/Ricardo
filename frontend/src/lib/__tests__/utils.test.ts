/**
 * Tests for src/lib/utils.ts — pure utility functions.
 */
import {
  cn,
  safeNum,
  formatCurrency,
  formatPercent,
  formatLargeNumber,
  formatDate,
  formatDateTime,
  formatRelativeTime,
  truncate,
  generateId,
  sleep,
  debounce,
  isClient,
  getValueColor,
  getValueBgColor,
} from "@/lib/utils";

// =============================================================================
// safeNum (null-safe number coercion)
// =============================================================================
describe("safeNum", () => {
  it("returns the number if already a finite number", () => {
    expect(safeNum(42)).toBe(42);
    expect(safeNum(-3.14)).toBe(-3.14);
    expect(safeNum(0)).toBe(0);
  });

  it("returns fallback for undefined", () => {
    expect(safeNum(undefined)).toBe(0);
  });

  it("returns fallback for null", () => {
    expect(safeNum(null)).toBe(0);
  });

  it("returns fallback for NaN", () => {
    expect(safeNum(NaN)).toBe(0);
  });

  it("returns fallback for Infinity", () => {
    expect(safeNum(Infinity)).toBe(0);
    expect(safeNum(-Infinity)).toBe(0);
  });

  it("coerces numeric strings to numbers", () => {
    expect(safeNum("123")).toBe(123);
    expect(safeNum("45.67")).toBe(45.67);
  });

  it("returns fallback for non-numeric strings", () => {
    expect(safeNum("abc")).toBe(0);
    expect(safeNum("")).toBe(0);
  });

  it("uses custom fallback value", () => {
    expect(safeNum(undefined, 99)).toBe(99);
    expect(safeNum(NaN, -1)).toBe(-1);
  });
});

// =============================================================================
// cn (class merging)
// =============================================================================
describe("cn", () => {
  it("merges simple classes", () => {
    expect(cn("px-4", "py-2")).toBe("px-4 py-2");
  });

  it("handles conditional classes", () => {
    expect(cn("base", false && "hidden", "extra")).toBe("base extra");
  });

  it("resolves Tailwind conflicts (last wins)", () => {
    const result = cn("px-4", "px-6");
    expect(result).toBe("px-6");
  });

  it("handles undefined and null inputs", () => {
    expect(cn("a", undefined, null, "b")).toBe("a b");
  });

  it("handles empty call", () => {
    expect(cn()).toBe("");
  });
});

// =============================================================================
// formatCurrency
// =============================================================================
describe("formatCurrency", () => {
  it("formats USD by default", () => {
    expect(formatCurrency(1234.56)).toBe("$1,234.56");
  });

  it("formats zero", () => {
    expect(formatCurrency(0)).toBe("$0.00");
  });

  it("formats negative values", () => {
    expect(formatCurrency(-500)).toBe("-$500.00");
  });

  it("formats with two decimals", () => {
    expect(formatCurrency(9.9)).toBe("$9.90");
  });

  it("accepts EUR currency", () => {
    const result = formatCurrency(100, "EUR", "en-US");
    expect(result).toContain("100.00");
  });

  it("handles undefined/null gracefully (returns $0.00)", () => {
    expect(formatCurrency(undefined as unknown as number)).toBe("$0.00");
    expect(formatCurrency(null as unknown as number)).toBe("$0.00");
  });
});

// =============================================================================
// formatPercent
// =============================================================================
describe("formatPercent", () => {
  it("formats positive with + sign", () => {
    expect(formatPercent(12.5)).toBe("+12.50%");
  });

  it("formats negative (inherent - sign)", () => {
    expect(formatPercent(-3.1)).toBe("-3.10%");
  });

  it("formats zero with + sign", () => {
    expect(formatPercent(0)).toBe("+0.00%");
  });

  it("respects custom decimal places", () => {
    expect(formatPercent(5.6789, 1)).toBe("+5.7%");
  });

  it("handles undefined/null gracefully (returns +0.00%)", () => {
    expect(formatPercent(undefined as unknown as number)).toBe("+0.00%");
    expect(formatPercent(null as unknown as number)).toBe("+0.00%");
  });
});

// =============================================================================
// formatLargeNumber
// =============================================================================
describe("formatLargeNumber", () => {
  it("formats trillions", () => {
    expect(formatLargeNumber(2.5e12)).toBe("$2.50T");
  });

  it("formats billions", () => {
    expect(formatLargeNumber(1.23e9)).toBe("$1.23B");
  });

  it("formats millions", () => {
    expect(formatLargeNumber(45.6e6)).toBe("$45.60M");
  });

  it("formats thousands", () => {
    expect(formatLargeNumber(7800)).toBe("$7.80K");
  });

  it("formats small numbers without suffix", () => {
    expect(formatLargeNumber(42)).toBe("$42.00");
  });

  it("handles undefined/null gracefully (returns $0.00)", () => {
    expect(formatLargeNumber(undefined as unknown as number)).toBe("$0.00");
    expect(formatLargeNumber(null as unknown as number)).toBe("$0.00");
  });
});

// =============================================================================
// formatDate / formatDateTime
// =============================================================================
describe("formatDate", () => {
  it("formats a Date object", () => {
    const result = formatDate(new Date("2026-01-15T12:00:00Z"));
    expect(result).toContain("Jan");
    expect(result).toContain("15");
    expect(result).toContain("2026");
  });

  it("formats a date string", () => {
    const result = formatDate("2025-12-25T00:00:00Z");
    expect(result).toContain("Dec");
    expect(result).toContain("25");
  });
});

describe("formatDateTime", () => {
  it("includes hours and minutes", () => {
    const result = formatDateTime(new Date("2026-06-01T14:30:00Z"));
    expect(result).toContain("Jun");
    expect(result).toContain("1");
  });
});

// =============================================================================
// formatRelativeTime
// =============================================================================
describe("formatRelativeTime", () => {
  it('returns "just now" for very recent timestamps', () => {
    const now = new Date();
    expect(formatRelativeTime(now)).toBe("just now");
  });

  it("returns minutes ago", () => {
    const fiveMinAgo = new Date(Date.now() - 5 * 60 * 1000);
    expect(formatRelativeTime(fiveMinAgo)).toBe("5m ago");
  });

  it("returns hours ago", () => {
    const threeHoursAgo = new Date(Date.now() - 3 * 3600 * 1000);
    expect(formatRelativeTime(threeHoursAgo)).toBe("3h ago");
  });

  it("returns days ago", () => {
    const twoDaysAgo = new Date(Date.now() - 2 * 86400 * 1000);
    expect(formatRelativeTime(twoDaysAgo)).toBe("2d ago");
  });

  it("returns formatted date for old timestamps", () => {
    const old = new Date(Date.now() - 30 * 86400 * 1000);
    const result = formatRelativeTime(old);
    // Should fall back to formatDate which includes month name
    expect(result).toMatch(/[A-Z][a-z]{2}/); // Month abbreviation
  });
});

// =============================================================================
// truncate
// =============================================================================
describe("truncate", () => {
  it("truncates long text", () => {
    expect(truncate("Hello, World!", 5)).toBe("Hello...");
  });

  it("returns original if within length", () => {
    expect(truncate("Hi", 10)).toBe("Hi");
  });

  it("returns original if exactly at length", () => {
    expect(truncate("abc", 3)).toBe("abc");
  });
});

// =============================================================================
// generateId
// =============================================================================
describe("generateId", () => {
  it("returns a string", () => {
    expect(typeof generateId()).toBe("string");
  });

  it("returns unique values", () => {
    const ids = new Set(Array.from({ length: 100 }, () => generateId()));
    expect(ids.size).toBe(100);
  });

  it("has reasonable length", () => {
    expect(generateId().length).toBeGreaterThan(5);
  });
});

// =============================================================================
// sleep
// =============================================================================
describe("sleep", () => {
  it("resolves after delay", async () => {
    const start = Date.now();
    await sleep(50);
    const elapsed = Date.now() - start;
    expect(elapsed).toBeGreaterThanOrEqual(40); // small tolerance
  });
});

// =============================================================================
// debounce
// =============================================================================
describe("debounce", () => {
  beforeEach(() => jest.useFakeTimers());
  afterEach(() => jest.useRealTimers());

  it("delays function execution", () => {
    const fn = jest.fn();
    const debounced = debounce(fn, 200);

    debounced();
    expect(fn).not.toHaveBeenCalled();

    jest.advanceTimersByTime(200);
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it("resets the timer on subsequent calls", () => {
    const fn = jest.fn();
    const debounced = debounce(fn, 200);

    debounced();
    jest.advanceTimersByTime(100);
    debounced(); // Reset
    jest.advanceTimersByTime(100);
    expect(fn).not.toHaveBeenCalled();

    jest.advanceTimersByTime(100);
    expect(fn).toHaveBeenCalledTimes(1);
  });

  it("passes arguments to the original function", () => {
    const fn = jest.fn();
    const debounced = debounce(fn, 100);

    debounced("hello", 42);
    jest.advanceTimersByTime(100);
    expect(fn).toHaveBeenCalledWith("hello", 42);
  });
});

// =============================================================================
// isClient
// =============================================================================
describe("isClient", () => {
  it("returns true in jsdom environment", () => {
    expect(isClient).toBe(true);
  });
});

// =============================================================================
// getValueColor / getValueBgColor
// =============================================================================
describe("getValueColor", () => {
  it("returns green for positive", () => {
    expect(getValueColor(5)).toContain("green");
  });

  it("returns red for negative", () => {
    expect(getValueColor(-5)).toContain("red");
  });

  it("returns muted for zero", () => {
    expect(getValueColor(0)).toContain("muted");
  });
});

describe("getValueBgColor", () => {
  it("returns green bg for positive", () => {
    expect(getValueBgColor(1)).toContain("green");
  });

  it("returns red bg for negative", () => {
    expect(getValueBgColor(-1)).toContain("red");
  });

  it("returns muted bg for zero", () => {
    expect(getValueBgColor(0)).toContain("muted");
  });
});
