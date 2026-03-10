/**
 * Tests for the Learn page.
 */
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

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

// Mock next/navigation
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/learn",
  useSearchParams: () => new URLSearchParams(),
}));

// Mock i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "learn.title": "Learn",
      };
      return map[key] || key;
    },
  }),
}));

// Mock API & auth store
jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "test@test.com", name: "Test User", username: "testuser", role: "user", is_admin: false },
      token: "test-token",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
  analysisApi: {},
  contentApi: {
    getLearnTopics: jest.fn().mockResolvedValue({
      topics: [
        { id: "portfolio-basics", title: "Portfolio Basics", description: "Learn the fundamentals", icon: "ChartPie", level: "beginner", articles: [{ title: "What is a Portfolio?", content: "Content", readTime: "5 min" }] },
        { id: "valuation-models", title: "Valuation Models", description: "DCF, DDM & more", icon: "Calculator", level: "intermediate", articles: [{ title: "Intro to DCF", content: "Content", readTime: "8 min" }] },
        { id: "technical-analysis", title: "Technical Analysis", description: "Chart patterns & indicators", icon: "ChartLineUp", level: "intermediate", articles: [{ title: "Moving Averages", content: "Content", readTime: "6 min" }] },
        { id: "risk-management", title: "Risk Management", description: "Protect your capital", icon: "ShieldCheck", level: "advanced", articles: [{ title: "VaR Explained", content: "Content", readTime: "10 min" }] },
        { id: "macro-economics", title: "Macro Economics", description: "Big-picture forces", icon: "Globe", level: "advanced", articles: [{ title: "Interest Rates", content: "Content", readTime: "7 min" }] },
        { id: "etfs-index-funds", title: "ETFs & Index Funds", description: "Passive investing", icon: "Stack", level: "beginner", articles: [{ title: "ETF Basics", content: "Content", readTime: "5 min" }] },
      ],
    }),
  },
}));

// Mock lib/utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// Mock components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

import LearnPage from "../page";

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
  );
}

describe("LearnPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it("renders without crashing", () => {
    renderWithProviders(<LearnPage />);
    expect(screen.getByText("Learn")).toBeInTheDocument();
  });

  it("displays the page subtitle", () => {
    renderWithProviders(<LearnPage />);
    expect(screen.getByText("Master investing concepts at your own pace")).toBeInTheDocument();
  });

  it("renders level filter buttons", () => {
    renderWithProviders(<LearnPage />);
    expect(screen.getByText("all")).toBeInTheDocument();
    expect(screen.getAllByText("beginner").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("intermediate").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("advanced").length).toBeGreaterThanOrEqual(1);
  });

  it("renders topic cards", async () => {
    renderWithProviders(<LearnPage />);
    await waitFor(() => {
      expect(screen.getByText("Portfolio Basics")).toBeInTheDocument();
      expect(screen.getByText("Valuation Models")).toBeInTheDocument();
      expect(screen.getByText("Technical Analysis")).toBeInTheDocument();
      expect(screen.getByText("Risk Management")).toBeInTheDocument();
      expect(screen.getByText("Macro Economics")).toBeInTheDocument();
      expect(screen.getByText("ETFs & Index Funds")).toBeInTheDocument();
    });
  });

  it("shows AI Professor CTA", () => {
    renderWithProviders(<LearnPage />);
    expect(screen.getByText("AI Professor")).toBeInTheDocument();
  });
});
