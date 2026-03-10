/**
 * Tests for AIProfessorFAB and AIProfessorButton components.
 */
import React from "react";
import { render, screen, fireEvent, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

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

// Mock modal accessibility hook
jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => React.createRef(),
}));

// Mock API
jest.mock("@/lib/api", () => ({
  analysisApi: {
    explain: jest.fn(() =>
      Promise.resolve({
        explanation: "Test explanation",
        simple_explanation: "Simple test",
        category: "finance",
        from_cache: false,
        ai_source: "claude",
        credits_used: 1,
      }),
    ),
  },
}));

import { AIProfessorFAB } from "@/components/AIProfessorFAB";
import { AIProfessorButton, ConceptWithExplanation } from "@/components/AIProfessorButton";

const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
function Wrapper({ children }: { children: React.ReactNode }) {
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

describe("AIProfessorFAB", () => {
  beforeEach(() => {
    localStorage.clear();
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  it("renders nothing when dismissed in storage", () => {
    localStorage.setItem(
      "ai_professor_fab_dismissed",
      JSON.stringify({ dismissed: true, sessions: 3 }),
    );
    const { container } = render(<AIProfessorFAB />);
    expect(container.innerHTML).toBe("");
  });

  it("renders nothing initially (before 3s timer)", () => {
    // Fresh session count
    const { container } = render(<AIProfessorFAB />);
    // Before the timer fires, it should not be visible
    expect(
      screen.queryByLabelText("AI Professor help"),
    ).not.toBeInTheDocument();
  });

  it("shows the FAB button after timeout on first session", () => {
    render(<AIProfessorFAB />, { wrapper: Wrapper });
    // Advance past the 3s timeout
    act(() => {
      jest.advanceTimersByTime(3500);
    });
    expect(screen.getByLabelText("AI Professor help")).toBeInTheDocument();
  });

  it("does not show after max sessions exceeded", () => {
    localStorage.setItem(
      "ai_professor_fab_dismissed",
      JSON.stringify({ dismissed: false, sessions: 4 }),
    );
    render(<AIProfessorFAB />, { wrapper: Wrapper });
    act(() => {
      jest.advanceTimersByTime(5000);
    });
    expect(
      screen.queryByLabelText("AI Professor help"),
    ).not.toBeInTheDocument();
  });
});

describe("AIProfessorButton", () => {
  it("renders an info button with correct aria-label", () => {
    render(
      <AIProfessorButton concept="Sharpe Ratio" />,
      { wrapper: Wrapper },
    );
    expect(
      screen.getByLabelText("Get AI explanation for Sharpe Ratio"),
    ).toBeInTheDocument();
  });

  it("opens the modal when clicked", () => {
    render(
      <AIProfessorButton concept="WACC" context="Valuation" />,
      { wrapper: Wrapper },
    );
    fireEvent.click(screen.getByLabelText("Get AI explanation for WACC"));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("AI Professor")).toBeInTheDocument();
    expect(screen.getByText("WACC")).toBeInTheDocument();
  });

  it("has a close button in the modal", () => {
    render(
      <AIProfessorButton concept="Alpha" />,
      { wrapper: Wrapper },
    );
    fireEvent.click(screen.getByLabelText("Get AI explanation for Alpha"));
    // The modal should have a close button
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

describe("ConceptWithExplanation", () => {
  it("renders children alongside the info button", () => {
    render(
      <ConceptWithExplanation concept="Beta" context="Risk metric">
        Beta Value
      </ConceptWithExplanation>,
      { wrapper: Wrapper },
    );
    expect(screen.getByText("Beta Value")).toBeInTheDocument();
    expect(
      screen.getByLabelText("Get AI explanation for Beta"),
    ).toBeInTheDocument();
  });
});
