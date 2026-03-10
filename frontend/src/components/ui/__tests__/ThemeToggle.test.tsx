/**
 * Tests for ThemeToggle component.
 */
import { render, screen } from "@/test-utils";
import userEvent from "@testing-library/user-event";

// We need to re-mock next-themes per test to control resolvedTheme
const mockSetTheme = jest.fn();

jest.mock("next-themes", () => ({
  useTheme: () => ({
    theme: "light",
    setTheme: mockSetTheme,
    resolvedTheme: "light",
    themes: ["light", "dark", "system"],
  }),
  ThemeProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

jest.mock("@phosphor-icons/react", () => ({
  Sun: (props: any) => <span data-testid="icon-sun" {...props} />,
  Moon: (props: any) => <span data-testid="icon-moon" {...props} />,
}));

import { ThemeToggle } from "@/components/ui/ThemeToggle";

describe("ThemeToggle", () => {
  beforeEach(() => {
    mockSetTheme.mockClear();
  });

  it("renders a button", () => {
    render(<ThemeToggle />);
    const btn = screen.getByRole("button");
    expect(btn).toBeInTheDocument();
  });

  it("has an accessible aria-label", () => {
    render(<ThemeToggle />);
    const btn = screen.getByRole("button");
    expect(btn).toHaveAttribute("aria-label");
    expect(btn.getAttribute("aria-label")).toMatch(/switch to/i);
  });

  it("shows Moon icon in light mode", () => {
    render(<ThemeToggle />);
    expect(screen.getByTestId("icon-moon")).toBeInTheDocument();
  });

  it("calls setTheme when clicked", async () => {
    const user = userEvent.setup();
    render(<ThemeToggle />);

    await user.click(screen.getByRole("button"));
    expect(mockSetTheme).toHaveBeenCalledWith("dark");
  });
});
