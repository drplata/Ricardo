/**
 * Tests for FAQAccordion and PricingInteractive client island components.
 */
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () => ({
  CaretDown: () => <span data-testid="caret-down" />,
  CaretUp: () => <span data-testid="caret-up" />,
  Check: () => <span data-testid="check" />,
  X: () => <span data-testid="x" />,
  Lightning: () => <span data-testid="lightning" />,
  ArrowRight: () => <span data-testid="arrow-right" />,
}));

// Mock next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// Mock lib/utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// Mock API (billingApi + contentApi used by PricingInteractive)
jest.mock("@/lib/api", () => ({
  billingApi: {
    getTiers: jest.fn().mockResolvedValue({
      tiers: [
        { name: "Free", monthly_price: 0, yearly_price: null },
        { name: "Starter", monthly_price: 15, yearly_price: 12 },
        { name: "Professional", monthly_price: 49, yearly_price: 39 },
      ],
    }),
  },
  contentApi: {
    getPricingFeatures: jest.fn().mockResolvedValue({
      features: [
        { label: "Portfolios", free: "3", starter: "10", pro: "Unlimited" },
        { label: "Strategy Explorer (all strategies)", free: true, starter: true, pro: true },
        { label: "Market data & news", free: true, starter: true, pro: true },
        { label: "AI-Powered deep analysis", free: false, starter: false, pro: true },
        { label: "Broker integration (SnapTrade)", free: false, starter: false, pro: true },
        { label: "API access", free: false, starter: false, pro: true },
      ],
    }),
  },
}));

import { FAQAccordion, type FAQItem } from "../FAQAccordion";
import { PricingInteractive } from "../PricingInteractive";

const newQC = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false } } });

function renderWithProviders(ui: React.ReactElement) {
  return render(
    <QueryClientProvider client={newQC()}>{ui}</QueryClientProvider>
  );
}

describe("FAQAccordion", () => {
  const item: FAQItem = {
    question: "What is Strategy Investor?",
    answer: "A robo-advisor platform for intelligent investing.",
    category: "general",
  };

  it("renders the question", () => {
    render(<FAQAccordion item={item} />);
    expect(screen.getByText("What is Strategy Investor?")).toBeInTheDocument();
  });

  it("does not show answer initially", () => {
    render(<FAQAccordion item={item} />);
    expect(screen.queryByText("A robo-advisor platform for intelligent investing.")).not.toBeInTheDocument();
  });

  it("shows caret down when collapsed", () => {
    render(<FAQAccordion item={item} />);
    expect(screen.getByTestId("caret-down")).toBeInTheDocument();
  });

  it("shows answer and caret up when clicked", () => {
    render(<FAQAccordion item={item} />);
    fireEvent.click(screen.getByText("What is Strategy Investor?"));
    expect(screen.getByText("A robo-advisor platform for intelligent investing.")).toBeInTheDocument();
    expect(screen.getByTestId("caret-up")).toBeInTheDocument();
  });

  it("hides answer when clicked again", () => {
    render(<FAQAccordion item={item} />);
    const button = screen.getByText("What is Strategy Investor?");
    fireEvent.click(button);
    expect(screen.getByText("A robo-advisor platform for intelligent investing.")).toBeInTheDocument();
    fireEvent.click(button);
    expect(screen.queryByText("A robo-advisor platform for intelligent investing.")).not.toBeInTheDocument();
  });
});

describe("PricingInteractive", () => {
  it("renders all three plan names", () => {
    renderWithProviders(<PricingInteractive />);
    // Plan names appear in both cards and feature comparison table
    expect(screen.getAllByText("Free").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Starter").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Professional").length).toBeGreaterThanOrEqual(1);
  });

  it("defaults to annual billing", () => {
    renderWithProviders(<PricingInteractive />);
    // Annual is selected — Starter = $12, Pro = $39 (from fallback while API loads)
    // Fallback: starterMonthly=15, annual = round(15*0.8)=12; proMonthly=49, annual=round(49*0.8)=39
    expect(screen.getByText("$12")).toBeInTheDocument();
    expect(screen.getByText("$39")).toBeInTheDocument();
  });

  it("shows monthly pricing when monthly selected", () => {
    renderWithProviders(<PricingInteractive />);
    fireEvent.click(screen.getByText("Monthly"));
    expect(screen.getByText("$15")).toBeInTheDocument();
    expect(screen.getByText("$49")).toBeInTheDocument();
  });

  it("switches back to annual pricing", () => {
    renderWithProviders(<PricingInteractive />);
    fireEvent.click(screen.getByText("Monthly"));
    expect(screen.getByText("$15")).toBeInTheDocument();
    // Click the Annual button
    fireEvent.click(screen.getByText("Annual"));
    expect(screen.getByText("$12")).toBeInTheDocument();
  });

  it("shows MOST POPULAR badge on Professional plan", () => {
    renderWithProviders(<PricingInteractive />);
    expect(screen.getByText("MOST POPULAR")).toBeInTheDocument();
  });

  it("shows feature comparison table", () => {
    renderWithProviders(<PricingInteractive />);
    expect(screen.getByText("Detailed Feature Comparison")).toBeInTheDocument();
    // Fallback features should show immediately
    expect(screen.getByText("Portfolios")).toBeInTheDocument();
    expect(screen.getByText("AI-Powered deep analysis")).toBeInTheDocument();
  });

  it("renders CTA links", () => {
    renderWithProviders(<PricingInteractive />);
    expect(screen.getByText("Get Started")).toBeInTheDocument();
    // Starter and Professional both have "Start Free Trial"
    expect(screen.getAllByText("Start Free Trial").length).toBeGreaterThanOrEqual(1);
  });
});
