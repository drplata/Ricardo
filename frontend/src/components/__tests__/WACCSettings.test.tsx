/**
 * Tests for WACCSettings component.
 */
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = (p: Record<string, unknown>) => (
          <span data-testid="icon" data-name={name} {...p} />
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

// Mock utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

import { WACCSettings } from "@/components/WACCSettings";

describe("WACCSettings", () => {
  const onChange = jest.fn();

  beforeEach(() => {
    onChange.mockClear();
  });

  it("renders the header with WACC Settings title", () => {
    render(<WACCSettings onChange={onChange} />);
    expect(screen.getByText("WACC Settings")).toBeInTheDocument();
  });

  it("shows default 10% indicator in header", () => {
    render(<WACCSettings onChange={onChange} />);
    expect(screen.getByText("(Default: 10%)")).toBeInTheDocument();
  });

  it("is collapsed by default", () => {
    render(<WACCSettings onChange={onChange} />);
    // Mode buttons should NOT be visible when collapsed
    expect(screen.queryByText("Default (10%)")).not.toBeInTheDocument();
  });

  it("expands when clicking the header", () => {
    render(<WACCSettings onChange={onChange} />);
    fireEvent.click(screen.getByText("WACC Settings"));
    expect(screen.getByText("Default (10%)")).toBeInTheDocument();
  });

  it("shows all three mode buttons when expanded", () => {
    render(<WACCSettings onChange={onChange} initialCollapsed={false} />);
    expect(screen.getByRole("button", { name: /Default \(10%\)/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Direct Input/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /CAPM/ })).toBeInTheDocument();
  });

  it("shows default mode info text", () => {
    render(<WACCSettings onChange={onChange} initialCollapsed={false} />);
    expect(
      screen.getByText(/Using the default WACC of/),
    ).toBeInTheDocument();
  });

  it("calls onChange with null in default mode", () => {
    render(<WACCSettings onChange={onChange} initialCollapsed={false} />);
    // The onChange is called on mount via useEffect
    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("switches to direct input mode", () => {
    render(<WACCSettings onChange={onChange} initialCollapsed={false} />);
    fireEvent.click(screen.getByRole("button", { name: /Direct Input/ }));
    expect(screen.getByText("WACC (%)")).toBeInTheDocument();
  });

  it("switches to component mode and shows CAPM fields", () => {
    render(<WACCSettings onChange={onChange} initialCollapsed={false} />);
    fireEvent.click(screen.getByRole("button", { name: /CAPM/ }));
    expect(screen.getByText("Cost of Equity (CAPM)")).toBeInTheDocument();
    expect(screen.getByText("Capital Structure")).toBeInTheDocument();
    expect(screen.getByText("Computed WACC")).toBeInTheDocument();
  });
});
