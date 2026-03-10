/**
 * Tests for Logo component.
 */
import { render, screen } from "@/test-utils";
import { Logo } from "@/components/ui/Logo";

describe("Logo", () => {
  it("renders a link to home", () => {
    render(<Logo />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "/");
  });

  it("shows the brand text by default", () => {
    render(<Logo />);
    expect(screen.getByText("Strategy")).toBeInTheDocument();
    expect(screen.getByText("Investor")).toBeInTheDocument();
  });

  it("hides text when showText is false", () => {
    render(<Logo showText={false} />);
    expect(screen.queryByText("Strategy")).not.toBeInTheDocument();
  });

  it("renders the logo image with alt text", () => {
    render(<Logo />);
    const img = screen.getByAltText("Strategy Investor");
    expect(img).toBeInTheDocument();
  });

  it("applies custom className", () => {
    render(<Logo className="my-custom" />);
    const link = screen.getByRole("link");
    expect(link.className).toContain("my-custom");
  });

  it("supports different sizes", () => {
    const { rerender } = render(<Logo size="sm" />);
    const imgSm = screen.getByAltText("Strategy Investor");
    expect(imgSm).toHaveAttribute("width", "32");

    rerender(<Logo size="lg" />);
    const imgLg = screen.getByAltText("Strategy Investor");
    expect(imgLg).toHaveAttribute("width", "56");
  });
});
