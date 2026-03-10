/**
 * Tests for MobileTabBar component.
 */
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { MobileTabBar } from "../MobileTabBar";

// Mock next/navigation
const mockPathname = jest.fn().mockReturnValue("/dashboard");
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname(),
}));

// Mock phosphor-icons — render simple spans with the label as data attribute
jest.mock("@phosphor-icons/react", () => ({
  House: (props: Record<string, unknown>) => (
    <span data-testid="icon-house" data-weight={props.weight} />
  ),
  Target: (props: Record<string, unknown>) => (
    <span data-testid="icon-target" data-weight={props.weight} />
  ),
  ChartPie: (props: Record<string, unknown>) => (
    <span data-testid="icon-chartpie" data-weight={props.weight} />
  ),
  ChartLine: (props: Record<string, unknown>) => (
    <span data-testid="icon-chartline" data-weight={props.weight} />
  ),
  DotsThreeCircle: (props: Record<string, unknown>) => (
    <span data-testid="icon-more" data-weight={props.weight} />
  ),
}));

describe("MobileTabBar", () => {
  beforeEach(() => {
    mockPathname.mockReturnValue("/dashboard");
  });

  it("renders all four tabs plus More button", () => {
    render(<MobileTabBar />);
    expect(screen.getByText("Home")).toBeInTheDocument();
    expect(screen.getByText("Strategies")).toBeInTheDocument();
    expect(screen.getByText("Portfolios")).toBeInTheDocument();
    expect(screen.getByText("Trading")).toBeInTheDocument();
    expect(screen.getByText("More")).toBeInTheDocument();
  });

  it("renders tab links with correct hrefs", () => {
    render(<MobileTabBar />);
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(4);
    expect(links[0]).toHaveAttribute("href", "/dashboard");
    expect(links[1]).toHaveAttribute("href", "/strategies");
    expect(links[2]).toHaveAttribute("href", "/portfolios");
    expect(links[3]).toHaveAttribute("href", "/trading");
  });

  it("highlights the active tab based on pathname", () => {
    mockPathname.mockReturnValue("/strategies");
    render(<MobileTabBar />);
    // Active tab should use "fill" weight
    expect(screen.getByTestId("icon-target")).toHaveAttribute(
      "data-weight",
      "fill",
    );
    // Inactive tabs should use "regular" weight
    expect(screen.getByTestId("icon-house")).toHaveAttribute(
      "data-weight",
      "regular",
    );
  });

  it("matches nested routes as active", () => {
    mockPathname.mockReturnValue("/portfolios/123/overview");
    render(<MobileTabBar />);
    expect(screen.getByTestId("icon-chartpie")).toHaveAttribute(
      "data-weight",
      "fill",
    );
  });

  it("calls onMoreClick when More button is pressed", () => {
    const handleMore = jest.fn();
    render(<MobileTabBar onMoreClick={handleMore} />);
    fireEvent.click(screen.getByText("More"));
    expect(handleMore).toHaveBeenCalledTimes(1);
  });

  it("does not crash when onMoreClick is undefined", () => {
    render(<MobileTabBar />);
    expect(() => fireEvent.click(screen.getByText("More"))).not.toThrow();
  });
});
