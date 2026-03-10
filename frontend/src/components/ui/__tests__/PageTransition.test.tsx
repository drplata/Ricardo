/**
 * Tests for PageTransition, StaggerContainer, StaggerItem, AnimatedCard.
 */
import React from "react";
import { render, screen } from "@testing-library/react";

// Mock framer-motion
jest.mock("framer-motion", () => ({
  motion: {
    div: React.forwardRef(({ children, className, ...props }: any, ref: any) => (
      <div ref={ref} className={className} data-testid="motion-div">
        {children}
      </div>
    )),
  },
  AnimatePresence: ({ children }: any) => <>{children}</>,
}));

import { PageTransition, StaggerContainer, StaggerItem, AnimatedCard } from "../PageTransition";

describe("PageTransition", () => {
  it("renders children", () => {
    render(
      <PageTransition>
        <p>Content</p>
      </PageTransition>,
    );
    expect(screen.getByText("Content")).toBeInTheDocument();
  });

  it("applies custom className", () => {
    const { container } = render(
      <PageTransition className="my-class">
        <p>Content</p>
      </PageTransition>,
    );
    expect(container.querySelector(".my-class")).toBeInTheDocument();
  });
});

describe("StaggerContainer", () => {
  it("renders children", () => {
    render(
      <StaggerContainer>
        <p>Staggered</p>
      </StaggerContainer>,
    );
    expect(screen.getByText("Staggered")).toBeInTheDocument();
  });

  it("applies custom className", () => {
    const { container } = render(
      <StaggerContainer className="stagger-class">
        <p>Item</p>
      </StaggerContainer>,
    );
    expect(container.querySelector(".stagger-class")).toBeInTheDocument();
  });
});

describe("StaggerItem", () => {
  it("renders children", () => {
    render(
      <StaggerItem>
        <p>Item</p>
      </StaggerItem>,
    );
    expect(screen.getByText("Item")).toBeInTheDocument();
  });
});

describe("AnimatedCard", () => {
  it("renders children with card class", () => {
    const { container } = render(
      <AnimatedCard>
        <p>Card Content</p>
      </AnimatedCard>,
    );
    expect(screen.getByText("Card Content")).toBeInTheDocument();
    expect(container.querySelector(".card")).toBeInTheDocument();
  });

  it("applies custom className", () => {
    const { container } = render(
      <AnimatedCard className="extra">
        <p>Card</p>
      </AnimatedCard>,
    );
    expect(container.querySelector(".extra")).toBeInTheDocument();
  });
});
