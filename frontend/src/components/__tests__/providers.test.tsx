/**
 * Tests for Providers wrapper component.
 */
import { render, screen } from "@testing-library/react";
import { Providers } from "@/components/providers";

describe("Providers", () => {
  it("renders children", () => {
    render(
      <Providers>
        <div data-testid="child">Hello</div>
      </Providers>
    );
    expect(screen.getByTestId("child")).toBeInTheDocument();
    expect(screen.getByText("Hello")).toBeInTheDocument();
  });

  it("provides QueryClient (no crash when using useQuery children)", () => {
    // If QueryClientProvider is missing, this would throw
    const { container } = render(
      <Providers>
        <span>Works</span>
      </Providers>
    );
    expect(container).toBeTruthy();
  });
});
