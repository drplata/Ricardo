/**
 * Tests for Skeleton UI primitives.
 */
import React from "react";
import { render, screen } from "@testing-library/react";
import {
  Skeleton,
  StatSkeleton,
  CardSkeleton,
  TableRowSkeleton,
  NewsItemSkeleton,
} from "../Skeleton";

describe("Skeleton", () => {
  it("renders with default classes", () => {
    const { container } = render(<Skeleton data-testid="skel" />);
    const el = container.firstElementChild!;
    expect(el.className).toContain("animate-pulse");
    expect(el.className).toContain("bg-muted");
  });

  it("accepts custom className", () => {
    const { container } = render(<Skeleton className="h-8 w-full" />);
    const el = container.firstElementChild!;
    expect(el.className).toContain("h-8");
    expect(el.className).toContain("w-full");
  });
});

describe("StatSkeleton", () => {
  it("renders two skeleton bars", () => {
    const { container } = render(<StatSkeleton />);
    const bars = container.querySelectorAll(".animate-pulse");
    expect(bars.length).toBeGreaterThanOrEqual(2);
  });

  it("accepts custom className", () => {
    const { container } = render(<StatSkeleton className="mt-4" />);
    expect(container.firstElementChild!.className).toContain("mt-4");
  });
});

describe("CardSkeleton", () => {
  it("renders default 3 lines plus title", () => {
    const { container } = render(<CardSkeleton />);
    const bars = container.querySelectorAll(".animate-pulse");
    // 1 title + 3 lines = 4
    expect(bars.length).toBe(4);
  });

  it("renders custom line count", () => {
    const { container } = render(<CardSkeleton lines={5} />);
    const bars = container.querySelectorAll(".animate-pulse");
    expect(bars.length).toBe(6); // 1 title + 5 lines
  });

  it("accepts custom className", () => {
    const { container } = render(<CardSkeleton className="my-class" />);
    expect(container.firstElementChild!.className).toContain("my-class");
  });
});

describe("TableRowSkeleton", () => {
  it("renders default rows and columns", () => {
    const { container } = render(<TableRowSkeleton />);
    // Default: 5 rows × 6 columns = 30 skeleton bars
    const bars = container.querySelectorAll(".animate-pulse.rounded");
    expect(bars.length).toBe(30);
  });

  it("renders custom rows and columns", () => {
    const { container } = render(<TableRowSkeleton rows={3} columns={4} />);
    const bars = container.querySelectorAll(".animate-pulse.rounded");
    expect(bars.length).toBe(12);
  });
});

describe("NewsItemSkeleton", () => {
  it("renders default 4 items", () => {
    const { container } = render(<NewsItemSkeleton />);
    // Each item has a thumbnail + 2 text bars = 3 pulses × 4 = 12
    const bars = container.querySelectorAll(".animate-pulse");
    expect(bars.length).toBeGreaterThanOrEqual(4);
  });

  it("renders custom count", () => {
    const { container } = render(<NewsItemSkeleton count={2} />);
    const items = container.querySelectorAll(".animate-pulse");
    expect(items.length).toBeGreaterThanOrEqual(2);
  });
});
