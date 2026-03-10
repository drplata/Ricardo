/**
 * Tests for the New Portfolio page.
 */
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// Mock Phosphor icons
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const Component = (p: Record<string, unknown>) => (
          <span data-testid="icon" data-name={name} {...p} />
        );
        Component.displayName = name;
        return Component;
      },
    }
  )
);

// Mock next/navigation
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/portfolios/new",
  useSearchParams: () => new URLSearchParams(),
}));

// Mock next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => <a href={href} {...rest}>{children}</a>;
});

// Mock API & auth store
jest.mock("@/lib/api", () => ({
  portfolioApi: {
    create: jest.fn().mockResolvedValue({ id: 1 }),
  },
  strategyApi: {
    list: jest.fn().mockResolvedValue({ strategies: [] }),
  },
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
}));

// Mock lib/utils
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// Mock sonner
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));

// Mock components
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));

import NewPortfolioPage from "../page";

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("NewPortfolioPage", () => {
  beforeEach(() => jest.clearAllMocks());

  it("renders without crashing", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
  });

  it("displays the Create Portfolio heading", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByRole("heading", { name: "Create Portfolio" })).toBeInTheDocument();
  });

  it("displays the subtitle", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByText("Set up a new investment portfolio")).toBeInTheDocument();
  });

  it("renders Portfolio Name input", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByText("Portfolio Name *")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("e.g., My Growth Portfolio")).toBeInTheDocument();
  });

  it("renders Description textarea", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByText("Description")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Optional description for your portfolio")).toBeInTheDocument();
  });

  it("renders Starting Capital input", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByText("Starting Capital *")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("10000")).toBeInTheDocument();
  });

  it("renders Cancel and Create Portfolio buttons", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByText("Cancel")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create Portfolio/ })).toBeInTheDocument();
  });

  it("has a back link to portfolios", () => {
    renderWithProviders(<NewPortfolioPage />);
    const backLink = screen.getByLabelText("Back to portfolios");
    expect(backLink).toBeInTheDocument();
    expect(backLink).toHaveAttribute("href", "/portfolios");
  });

  it("renders strategy selection section", () => {
    renderWithProviders(<NewPortfolioPage />);
    expect(screen.getByText("Select Strategies (Optional)")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Search strategies...")).toBeInTheDocument();
  });
});
