/**
 * Tests for Breadcrumbs component.
 */
import React from "react";
import { render, screen } from "@/test-utils";

// Mock next/navigation
const mockPathname = jest.fn();
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname(),
}));

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () => ({
  CaretRight: () => <span data-testid="caret" />,
  House: () => <span data-testid="house" />,
}));

import { Breadcrumbs } from "../Breadcrumbs";

describe("Breadcrumbs", () => {
  it("renders nothing on /dashboard", () => {
    mockPathname.mockReturnValue("/dashboard");
    const { container } = render(<Breadcrumbs />);
    expect(container.innerHTML).toBe("");
  });

  it("renders nothing when pathname is null", () => {
    mockPathname.mockReturnValue(null);
    const { container } = render(<Breadcrumbs />);
    expect(container.innerHTML).toBe("");
  });

  it("renders home icon link", () => {
    mockPathname.mockReturnValue("/strategies");
    render(<Breadcrumbs />);
    expect(screen.getByTestId("house")).toBeInTheDocument();
  });

  it("renders breadcrumb nav with aria-label", () => {
    mockPathname.mockReturnValue("/strategies");
    render(<Breadcrumbs />);
    expect(screen.getByLabelText("Breadcrumb")).toBeInTheDocument();
  });

  it("renders a single segment for /strategies", () => {
    mockPathname.mockReturnValue("/strategies");
    render(<Breadcrumbs />);
    // The last segment is not a link (it's a span)
    expect(screen.getByTestId("caret")).toBeInTheDocument();
  });

  it("renders multiple segments for nested paths", () => {
    mockPathname.mockReturnValue("/portfolios/details");
    render(<Breadcrumbs />);
    const carets = screen.getAllByTestId("caret");
    expect(carets.length).toBe(2);
  });

  it("skips analytics when followed by advanced", () => {
    mockPathname.mockReturnValue("/analytics/advanced");
    render(<Breadcrumbs />);
    // Should only show one caret (for "advanced"), not two
    const carets = screen.getAllByTestId("caret");
    expect(carets.length).toBe(1);
  });

  it("capitalizes unknown segments", () => {
    mockPathname.mockReturnValue("/some-custom-page");
    render(<Breadcrumbs />);
    // Should render "Some Custom Page" (title-cased, hyphens → spaces)
    expect(screen.getByText("Some Custom Page")).toBeInTheDocument();
  });
});
