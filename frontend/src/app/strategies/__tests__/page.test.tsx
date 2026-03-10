/**
 * Tests for the Strategies page.
 */
import { render, screen, waitFor } from "@testing-library/react";

// Mock Phosphor icons
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: any) => <span data-testid="icon" data-name={String(prop)} {...props} />;
      },
    }
  );
});

// Mock next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// Mock next/navigation
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/strategies",
  useSearchParams: () => new URLSearchParams(),
}));

// Mock i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "strategies.title": "Investment Strategies",
      };
      return map[key] || key;
    },
  }),
}));

// Mock API
const mockStrategyList = jest.fn().mockResolvedValue({
  strategies: [
    {
      strategy_id: 1,
      slug: "value-investing",
      name: "Value Investing",
      description: "Buy undervalued stocks based on fundamental analysis",
      category: "value",
      sub_category: null,
      risk_level: "moderate",
      expected_annual_return: 0.12,
      expected_volatility: 0.15,
      expected_max_drawdown: 0.25,
      expected_sharpe_ratio: 0.8,
      time_horizon: "long_term",
      suitable_for_beginners: true,
      minimum_capital: 1000,
    },
  ],
});

jest.mock("@/lib/api", () => ({
  strategyApi: {
    list: () => mockStrategyList(),
  },
}));

// Mock AuthenticatedLayout
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

// Mock AIProfessorButton
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

import StrategiesPage from "../page";

describe("StrategiesPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders without crashing", async () => {
    render(<StrategiesPage />);
    await waitFor(() => {
      expect(screen.getByText("Investment Strategies")).toBeInTheDocument();
    });
  });

  it("displays the page heading", async () => {
    render(<StrategiesPage />);
    expect(screen.getByText("Investment Strategies")).toBeInTheDocument();
  });

  it("renders search input", () => {
    render(<StrategiesPage />);
    expect(screen.getByPlaceholderText("Search strategies...")).toBeInTheDocument();
  });

  it("renders filter controls", () => {
    render(<StrategiesPage />);
    expect(screen.getByLabelText("Filter by category")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by risk level")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by time horizon")).toBeInTheDocument();
  });

  it("renders sort control", () => {
    render(<StrategiesPage />);
    expect(screen.getByLabelText("Sort strategies by")).toBeInTheDocument();
  });

  it("renders strategy cards after loading", async () => {
    render(<StrategiesPage />);
    await waitFor(() => {
      // "Value Investing" appears in both the category <option> and the card <h3>
      const matches = screen.getAllByText("Value Investing");
      expect(matches.length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText(/View Strategy/)).toBeInTheDocument();
  });

  it("has a Get Started link", () => {
    render(<StrategiesPage />);
    const link = screen.getByText("Get Started");
    expect(link.closest("a")).toHaveAttribute("href", "/register");
  });
});
