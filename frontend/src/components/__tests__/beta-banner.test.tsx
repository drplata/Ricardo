/**
 * Tests for BetaBanner component.
 */
import { render, screen } from "@/test-utils";
import userEvent from "@testing-library/user-event";
import { BetaBanner, BetaDisclaimer } from "@/components/beta-banner";

// Mock Phosphor icons to simple spans
jest.mock("@phosphor-icons/react", () => ({
  X: (props: any) => <span data-testid="icon-x" {...props} />,
  Sparkle: (props: any) => <span data-testid="icon-sparkle" {...props} />,
  Gift: (props: any) => <span data-testid="icon-gift" {...props} />,
}));

describe("BetaBanner", () => {
  it("renders the banner with BETA text", () => {
    render(<BetaBanner />);
    expect(screen.getByText("BETA")).toBeInTheDocument();
  });

  it("shows the discount code", () => {
    render(<BetaBanner />);
    expect(screen.getByText("BETA80")).toBeInTheDocument();
  });

  it("shows 80% OFF", () => {
    render(<BetaBanner />);
    expect(screen.getByText("80% OFF")).toBeInTheDocument();
  });

  it("has a dismiss button with aria-label", () => {
    render(<BetaBanner />);
    const btn = screen.getByRole("button", { name: /dismiss banner/i });
    expect(btn).toBeInTheDocument();
  });

  it("hides when dismiss button is clicked", async () => {
    const user = userEvent.setup();
    render(<BetaBanner />);

    expect(screen.getByText("BETA")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /dismiss banner/i }));

    expect(screen.queryByText("BETA")).not.toBeInTheDocument();
  });
});

describe("BetaDisclaimer", () => {
  it("renders the disclaimer text", () => {
    render(<BetaDisclaimer />);
    expect(screen.getByText("Beta Version Disclaimer")).toBeInTheDocument();
  });

  it("contains responsibility warning", () => {
    render(<BetaDisclaimer />);
    expect(
      screen.getByText(/investment decisions are your own responsibility/i)
    ).toBeInTheDocument();
  });
});
