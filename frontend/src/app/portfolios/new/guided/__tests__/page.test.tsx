/**
 * Tests for the Guided Portfolio Creation Wizard (Phase 1D).
 *
 * Covers: rendering, step navigation, risk questionnaire, goal selection,
 * capital/timeline input, sector preferences, strategy selection, submission,
 * success view, error handling, stepper UI.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mock Phosphor icons ──────────────────────────────────────────────────
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: Record<string, unknown>) => (
          <span data-testid="icon" data-name={String(prop)} {...props} />
        );
      },
    },
  );
});

// ── Mock Sonner ──────────────────────────────────────────────────────────
const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

// ── Mock next/navigation ─────────────────────────────────────────────────
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/portfolios/new/guided",
  useSearchParams: () => new URLSearchParams(),
}));

// ── Mock next/link ───────────────────────────────────────────────────────
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: Record<string, unknown>) => (
    <a href={href as string} {...rest}>
      {children as React.ReactNode}
    </a>
  );
});

// ── Mock i18n ────────────────────────────────────────────────────────────
jest.mock("@/lib/i18n", () => ({
  useI18n: () => ({
    t: (key: string) => key,
  }),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// ── Mock GlassCard components ────────────────────────────────────────────
jest.mock("@/components/ui/GlassCard", () => ({
  PageHeader: ({ title, subtitle }: { title?: string; subtitle?: string }) => (
    <div data-testid="page-header">
      <h1>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
    </div>
  ),
  SectionHeader: ({ title }: { title?: string }) => (
    <h2 data-testid="section-header">{title}</h2>
  ),
}));

// ── Mock AuthGuard ───────────────────────────────────────────────────────
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

// ── Mock @/lib/utils ─────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
  formatCurrency: (v: number) => `$${v.toLocaleString()}`,
}));

// ── Mock API ─────────────────────────────────────────────────────────────
const mockGuidedCreate = jest.fn();
const mockRecommendations = jest.fn();
jest.mock("@/lib/api", () => ({
  portfolioApi: {
    guidedCreate: (...args: unknown[]) => mockGuidedCreate(...args),
  },
  strategyApi: {
    recommendations: (...args: unknown[]) => mockRecommendations(...args),
  },
  useAuthStore: () => ({
    isAuthenticated: true,
    token: "mock-token",
    user: { id: "1", name: "Test User" },
  }),
}));

// ── Test Helpers ─────────────────────────────────────────────────────────

import GuidedPortfolioPage from "../page";

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}

function renderPage() {
  return render(<GuidedPortfolioPage />, { wrapper: createWrapper() });
}

// Helper to answer all 5 risk questions
function answerAllRiskQuestions() {
  // Each question has 4 answer buttons; click the first answer for each
  const allButtons = screen.getAllByRole("button");
  // Risk questions start after the stepper buttons (5 stepper buttons)
  // and before the navigation buttons. We need to find the answer buttons.
  // Each question has 4 answers, 5 questions = 20 answer buttons
  const answerButtons = allButtons.filter((btn) => {
    const text = btn.textContent || "";
    return text.startsWith("guided_wizard.risk_answer_");
  });

  // Click first answer for each of the 5 questions
  for (let i = 0; i < 5; i++) {
    const btn = answerButtons[i * 4];
    if (btn) fireEvent.click(btn);
  }
}

// ── Tests ────────────────────────────────────────────────────────────────

describe("GuidedPortfolioPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockRecommendations.mockResolvedValue({
      recommendations: [
        {
          strategy_id: 1,
          name: "Test Strategy",
          slug: "test-strategy",
          category: "value",
          risk_level: "moderate",
          description: "A test strategy",
          suitability_score: 85,
          expected_return: 12.5,
          dynamic_expected_return: null,
          expected_volatility: 8.2,
          expected_sharpe: 1.5,
          match_reasons: ["Value approach", "Low risk"],
          top_aligned_tickers: ["AAPL", "MSFT", "GOOGL"],
        },
      ],
    });
    mockGuidedCreate.mockResolvedValue({
      portfolio_id: "42",
      portfolio_name: "My Portfolio",
      strategy_id: 1,
      strategy_name: "Test Strategy",
      capital: 10000,
      positions_created: 3,
      target_allocation: { AAPL: 0.4, MSFT: 0.35, GOOGL: 0.25 },
      message: "Portfolio created with 3 positions",
    });
  });

  // ─── Rendering ──────────────────────────────────────────────────────

  it("renders the wizard page with title", () => {
    renderPage();
    expect(screen.getByTestId("page-header")).toBeInTheDocument();
    expect(screen.getByText("guided_wizard.title")).toBeInTheDocument();
  });

  it("renders the 5-step stepper navigation", () => {
    renderPage();
    const nav = screen.getByRole("navigation", { name: /wizard steps/i });
    expect(nav).toBeInTheDocument();
    // Step labels appear in both stepper and SectionHeader, so use getAllByText
    expect(screen.getAllByText("guided_wizard.step_risk").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("guided_wizard.step_goals").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("guided_wizard.step_capital").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("guided_wizard.step_preferences").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("guided_wizard.step_strategy").length).toBeGreaterThanOrEqual(1);
  });

  it("starts on the risk step", () => {
    renderPage();
    // Question renders as "{index}. {t(questionKey)}" → "1. guided_wizard.risk_question_1"
    expect(
      screen.getByText(/guided_wizard\.risk_question_1/),
    ).toBeInTheDocument();
  });

  it("has a back link to /portfolios/new", () => {
    renderPage();
    const backLink = screen.getByLabelText("Back");
    expect(backLink).toHaveAttribute("href", "/portfolios/new");
  });

  // ─── Risk Step ──────────────────────────────────────────────────────

  it("displays 5 risk questions", () => {
    renderPage();
    // Questions render as "{index}. {t(questionKey)}" so use regex
    for (let i = 1; i <= 5; i++) {
      expect(
        screen.getByText(new RegExp(`guided_wizard\\.risk_question_${i}`)),
      ).toBeInTheDocument();
    }
  });

  it("displays 4 answers per question", () => {
    renderPage();
    const answer1a = screen.getByText("guided_wizard.risk_answer_1a");
    expect(answer1a).toBeInTheDocument();
    const answer5d = screen.getByText("guided_wizard.risk_answer_5d");
    expect(answer5d).toBeInTheDocument();
  });

  it("next button is disabled when not all risk questions answered", () => {
    renderPage();
    const nextBtn = screen.getByText("common.next");
    expect(nextBtn).toBeDisabled();
  });

  it("shows risk score after answering some questions", () => {
    renderPage();
    // Answer first question
    fireEvent.click(screen.getByText("guided_wizard.risk_answer_1a"));
    // Risk score display should appear
    expect(
      screen.getByText("guided_wizard.your_risk_score"),
    ).toBeInTheDocument();
  });

  it("enables next button when all risk questions answered", () => {
    renderPage();
    answerAllRiskQuestions();
    const nextBtn = screen.getByText("common.next");
    expect(nextBtn).not.toBeDisabled();
  });

  // ─── Step Navigation ────────────────────────────────────────────────

  it("advances to goals step when clicking next", () => {
    renderPage();
    answerAllRiskQuestions();
    fireEvent.click(screen.getByText("common.next"));
    // Goal step should now be visible
    expect(screen.getByText("guided_wizard.goal_growth")).toBeInTheDocument();
  });

  it("previous button is hidden on first step", () => {
    renderPage();
    const prevButtons = screen
      .getAllByRole("button")
      .filter((b) => b.textContent?.includes("common.previous"));
    // Previous button exists but is invisible
    expect(prevButtons.length).toBe(1);
    expect(prevButtons[0]!.className).toContain("invisible");
  });

  it("can go back from goals to risk step", () => {
    renderPage();
    answerAllRiskQuestions();
    fireEvent.click(screen.getByText("common.next"));
    // Now on goals step
    expect(screen.getByText("guided_wizard.goal_growth")).toBeInTheDocument();
    // Click previous
    fireEvent.click(screen.getByText("common.previous"));
    // Back on risk step — question renders with number prefix
    expect(
      screen.getByText(/guided_wizard\.risk_question_1/),
    ).toBeInTheDocument();
  });

  // ─── Goals Step ─────────────────────────────────────────────────────

  it("displays 6 goal options", () => {
    renderPage();
    answerAllRiskQuestions();
    fireEvent.click(screen.getByText("common.next"));

    const goalLabels = [
      "guided_wizard.goal_growth",
      "guided_wizard.goal_income",
      "guided_wizard.goal_preservation",
      "guided_wizard.goal_balanced",
      "guided_wizard.goal_retirement",
      "guided_wizard.goal_education",
    ];
    goalLabels.forEach((label) => {
      expect(screen.getByText(label)).toBeInTheDocument();
    });
  });

  it("next is disabled until a goal is selected", () => {
    renderPage();
    answerAllRiskQuestions();
    fireEvent.click(screen.getByText("common.next"));
    // On goals step
    expect(screen.getByText("common.next")).toBeDisabled();
  });

  it("enables next after selecting a goal", () => {
    renderPage();
    answerAllRiskQuestions();
    fireEvent.click(screen.getByText("common.next"));
    // Select growth goal
    fireEvent.click(screen.getByText("guided_wizard.goal_growth"));
    expect(screen.getByText("common.next")).not.toBeDisabled();
  });

  // ─── Capital Step ───────────────────────────────────────────────────

  function navigateToCapitalStep() {
    answerAllRiskQuestions();
    fireEvent.click(screen.getByText("common.next")); // → goals
    fireEvent.click(screen.getByText("guided_wizard.goal_growth"));
    fireEvent.click(screen.getByText("common.next")); // → capital
  }

  it("renders capital input with label", () => {
    renderPage();
    navigateToCapitalStep();
    // Component renders t("guided_wizard.initial_capital") + " *"
    expect(
      screen.getByText(/guided_wizard\.initial_capital/),
    ).toBeInTheDocument();
  });

  it("next disabled when capital below 100", () => {
    renderPage();
    navigateToCapitalStep();
    const capitalInput = screen.getByPlaceholderText("10000");
    fireEvent.change(capitalInput, { target: { value: "50" } });
    expect(screen.getByText("common.next")).toBeDisabled();
  });

  it("next enabled when capital >= 100", () => {
    renderPage();
    navigateToCapitalStep();
    const capitalInput = screen.getByPlaceholderText("10000");
    fireEvent.change(capitalInput, { target: { value: "10000" } });
    expect(screen.getByText("common.next")).not.toBeDisabled();
  });

  // ─── Preferences Step ──────────────────────────────────────────────

  function navigateToPreferencesStep() {
    navigateToCapitalStep();
    const capitalInput = screen.getByPlaceholderText("10000");
    fireEvent.change(capitalInput, { target: { value: "10000" } });
    fireEvent.click(screen.getByText("common.next")); // → preferences
  }

  it("preferences step is always advanceable (all optional)", () => {
    renderPage();
    navigateToPreferencesStep();
    expect(screen.getByText("common.next")).not.toBeDisabled();
  });

  it("displays sector options", () => {
    renderPage();
    navigateToPreferencesStep();
    // Each sector appears twice: preferred list + excluded list
    expect(screen.getAllByText("Technology")).toHaveLength(2);
    expect(screen.getAllByText("Healthcare")).toHaveLength(2);
  });

  it("displays ESG toggle", () => {
    renderPage();
    navigateToPreferencesStep();
    // Component uses t("guided_wizard.esg_only")
    expect(
      screen.getByText("guided_wizard.esg_only"),
    ).toBeInTheDocument();
  });

  it("displays experience level options", () => {
    renderPage();
    navigateToPreferencesStep();
    // Component uses t("guided_wizard.experience_level")
    expect(
      screen.getByText("guided_wizard.experience_level"),
    ).toBeInTheDocument();
  });

  // ─── Strategy Step ─────────────────────────────────────────────────

  function navigateToStrategyStep() {
    navigateToPreferencesStep();
    fireEvent.click(screen.getByText("common.next")); // → strategy
  }

  it("shows strategy recommendations", async () => {
    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(screen.getByText("Test Strategy")).toBeInTheDocument();
    });
  });

  it("shows create portfolio button on last step", async () => {
    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(
        screen.getByText("guided_wizard.create_portfolio"),
      ).toBeInTheDocument();
    });
  });

  it("create button disabled until strategy selected", async () => {
    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(screen.getByText("Test Strategy")).toBeInTheDocument();
    });

    const createBtn = screen.getByText("guided_wizard.create_portfolio");
    expect(createBtn).toBeDisabled();
  });

  // ─── Submission ────────────────────────────────────────────────────

  it("calls portfolioApi.guidedCreate on submit", async () => {
    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(screen.getByText("Test Strategy")).toBeInTheDocument();
    });

    // Select the strategy
    fireEvent.click(screen.getByText("Test Strategy"));

    // Click create
    const createBtn = screen.getByText("guided_wizard.create_portfolio");
    fireEvent.click(createBtn);

    await waitFor(() => {
      expect(mockGuidedCreate).toHaveBeenCalledTimes(1);
    });

    // Verify payload structure
    const payload = mockGuidedCreate.mock.calls[0][0];
    expect(payload.risk_score).toBeGreaterThanOrEqual(1);
    expect(payload.risk_score).toBeLessThanOrEqual(10);
    expect(payload.investment_goal).toBe("growth");
    expect(payload.capital).toBe(10000);
    expect(payload.strategy_id).toBe(1);
  });

  it("shows success view after creation", async () => {
    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(screen.getByText("Test Strategy")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Test Strategy"));
    fireEvent.click(screen.getByText("guided_wizard.create_portfolio"));

    await waitFor(() => {
      expect(
        screen.getByText("guided_wizard.success_title"),
      ).toBeInTheDocument();
    });

    expect(screen.getByText("My Portfolio")).toBeInTheDocument();
    expect(mockToast.success).toHaveBeenCalled();
  });

  it("shows error toast on creation failure", async () => {
    mockGuidedCreate.mockRejectedValueOnce(new Error("Server error"));

    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(screen.getByText("Test Strategy")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Test Strategy"));
    fireEvent.click(screen.getByText("guided_wizard.create_portfolio"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Server error");
    });
  });

  // ─── Success View ──────────────────────────────────────────────────

  it("success view has links to portfolios", async () => {
    renderPage();
    navigateToStrategyStep();

    await waitFor(() => {
      expect(screen.getByText("Test Strategy")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Test Strategy"));
    fireEvent.click(screen.getByText("guided_wizard.create_portfolio"));

    await waitFor(() => {
      expect(
        screen.getByText("guided_wizard.success_title"),
      ).toBeInTheDocument();
    });

    expect(
      screen.getByText("guided_wizard.back_to_portfolios"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("guided_wizard.view_portfolio"),
    ).toBeInTheDocument();
  });

  // ─── Stepper UI ────────────────────────────────────────────────────

  it("marks current step with aria-current", () => {
    renderPage();
    // "guided_wizard.step_risk" appears in stepper AND SectionHeader, so find within nav
    const nav = screen.getByRole("navigation", { name: /wizard steps/i });
    const stepperButtons = nav.querySelectorAll("button");
    // First stepper button is the risk step
    expect(stepperButtons[0]).toHaveAttribute("aria-current", "step");
  });

  it("disables future steps in stepper", () => {
    renderPage();
    const nav = screen.getByRole("navigation", { name: /wizard steps/i });
    const stepperButtons = nav.querySelectorAll("button");
    // Second stepper button (goals) should be disabled on step 1
    expect(stepperButtons[1]).toBeDisabled();
  });
});
