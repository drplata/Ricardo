/**
 * Tests for Onboarding components: WelcomeModal and OnboardingChecklist.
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

// Mock next/link
jest.mock("next/link", () => ({
  __esModule: true,
  default: ({
    children,
    href,
    ...props
  }: {
    children: React.ReactNode;
    href: string;
    [key: string]: unknown;
  }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

// Mock modal accessibility hook
jest.mock("@/hooks/useModalAccessibility", () => ({
  useModalAccessibility: () => React.createRef(),
}));

import { WelcomeModal, OnboardingChecklist } from "@/components/Onboarding";

describe("WelcomeModal", () => {
  beforeEach(() => {
    // Clear localStorage before each test
    localStorage.clear();
  });

  it("renders nothing when dismissed in storage", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({ dismissed: true, completedSteps: [], firstSeen: new Date().toISOString() }),
    );
    const { container } = render(<WelcomeModal />);
    expect(container.innerHTML).toBe("");
  });

  it("shows the modal when brand new (firstSeen within 30s)", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: false,
        completedSteps: [],
        firstSeen: new Date().toISOString(),
      }),
    );
    render(<WelcomeModal userName="Ricardo" />);
    expect(screen.getByText(/Welcome.*Ricardo/)).toBeInTheDocument();
  });

  it("shows the four onboarding step previews", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: false,
        completedSteps: [],
        firstSeen: new Date().toISOString(),
      }),
    );
    render(<WelcomeModal />);
    expect(screen.getByText("Explore investment strategies")).toBeInTheDocument();
    expect(screen.getByText("Create your first portfolio")).toBeInTheDocument();
    expect(screen.getByText("Build a watchlist")).toBeInTheDocument();
    expect(screen.getByText("Ask the AI Professor")).toBeInTheDocument();
  });

  it("has a Let's Go button that dismisses", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: false,
        completedSteps: [],
        firstSeen: new Date().toISOString(),
      }),
    );
    render(<WelcomeModal />);
    const btn = screen.getByText(/Let.*s Go/i);
    expect(btn).toBeInTheDocument();
    fireEvent.click(btn);
    // After clicking, modal should close
    expect(screen.queryByText(/Let.*s Go/i)).not.toBeInTheDocument();
  });
});

describe("OnboardingChecklist", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("renders the checklist when not dismissed and steps remain", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: false,
        completedSteps: [],
        firstSeen: new Date(Date.now() - 60000).toISOString(),
      }),
    );
    render(<OnboardingChecklist />);
    expect(screen.getByText("Getting Started")).toBeInTheDocument();
  });

  it("shows progress counter", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: false,
        completedSteps: ["explore_strategies"],
        firstSeen: new Date(Date.now() - 60000).toISOString(),
      }),
    );
    render(<OnboardingChecklist />);
    expect(screen.getByText("1/4")).toBeInTheDocument();
  });

  it("renders nothing when dismissed", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: true,
        completedSteps: [],
        firstSeen: new Date(Date.now() - 60000).toISOString(),
      }),
    );
    const { container } = render(<OnboardingChecklist />);
    expect(screen.queryByText("Getting Started")).not.toBeInTheDocument();
  });

  it("renders nothing when all steps complete", () => {
    localStorage.setItem(
      "onboarding_state",
      JSON.stringify({
        dismissed: false,
        completedSteps: [
          "explore_strategies",
          "create_portfolio",
          "set_watchlist",
          "try_ai_professor",
        ],
        firstSeen: new Date(Date.now() - 60000).toISOString(),
      }),
    );
    const { container } = render(<OnboardingChecklist />);
    expect(screen.queryByText("Getting Started")).not.toBeInTheDocument();
  });
});
