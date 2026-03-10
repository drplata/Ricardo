/**
 * Tests for the RL Lab Dashboard page (Phase 3).
 *
 * Covers: rendering, empty state, create form, models table, status badges,
 * training progress polling, model detail view, deploy/predict/delete flows,
 * error states, responsive layout.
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

// ── Mock Recharts ────────────────────────────────────────────────────────
jest.mock("recharts", () => ({
  PieChart: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-pie-chart">{children as React.ReactNode}</div>
  ),
  Pie: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-pie">{children as React.ReactNode}</div>
  ),
  Cell: () => <div data-testid="mock-cell" />,
  ResponsiveContainer: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-responsive-container">{children as React.ReactNode}</div>
  ),
  Tooltip: () => null,
  BarChart: ({ children }: Record<string, unknown>) => (
    <div data-testid="mock-bar-chart">{children as React.ReactNode}</div>
  ),
  Bar: () => null,
  XAxis: () => null,
  YAxis: () => null,
  CartesianGrid: () => null,
  Legend: () => null,
}));

// ── Mock Sonner ──────────────────────────────────────────────────────────
const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

// ── Mock next/navigation ─────────────────────────────────────────────────
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/rl-lab",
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
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "rl_lab.title": "Reinforcement Learning Lab",
        "rl_lab.subtitle": "Train AI models to optimize portfolio allocations",
        "rl_lab.create_model": "Train New Model",
        "rl_lab.model_name": "Model Name",
        "rl_lab.description": "Description",
        "rl_lab.symbols": "Symbols",
        "rl_lab.reward_config": "Reward Configuration",
        "rl_lab.training_params": "Training Parameters",
        "rl_lab.total_timesteps": "Total Timesteps",
        "rl_lab.learning_rate": "Learning Rate",
        "rl_lab.lookback": "Lookback Window (days)",
        "rl_lab.train": "Start Training",
        "rl_lab.status": "Status",
        "rl_lab.deploy": "Deploy to Portfolio",
        "rl_lab.predict": "Get Allocation",
        "rl_lab.no_models": "No models yet. Train your first RL model!",
        "rl_lab.sharpe_val": "Sharpe (Val)",
      };
      return map[key] || key;
    },
    locale: "en",
  }),
}));

// ── Mock API ─────────────────────────────────────────────────────────────
const mockRlLabApi = {
  list: jest.fn(),
  create: jest.fn(),
  get: jest.fn(),
  getStatus: jest.fn(),
  deploy: jest.fn(),
  predict: jest.fn(),
  delete: jest.fn(),
};

const mockUseAuthStore = jest.fn(() => ({ token: "test-token", user: { id: 1 } }));

jest.mock("@/lib/api", () => ({
  rlLabApi: {
    list: (...args: unknown[]) => mockRlLabApi.list(...args),
    create: (...args: unknown[]) => mockRlLabApi.create(...args),
    get: (...args: unknown[]) => mockRlLabApi.get(...args),
    getStatus: (...args: unknown[]) => mockRlLabApi.getStatus(...args),
    deploy: (...args: unknown[]) => mockRlLabApi.deploy(...args),
    predict: (...args: unknown[]) => mockRlLabApi.predict(...args),
    delete: (...args: unknown[]) => mockRlLabApi.delete(...args),
  },
  useAuthStore: (...args: Parameters<typeof mockUseAuthStore>) => mockUseAuthStore(...args),
}));

// ── Mock AuthGuard and AuthenticatedLayout ───────────────────────────────
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="authenticated-layout">{children}</div>
  ),
}));

// ── Mock GlassCard ───────────────────────────────────────────────────────
jest.mock("@/components/ui/GlassCard", () => ({
  GlassCard: ({
    children,
    className,
    "data-testid": testId,
  }: {
    children: React.ReactNode;
    className?: string;
    "data-testid"?: string;
    hoverGlow?: boolean;
  }) => (
    <div data-testid={testId || "glass-card"} className={className}>
      {children}
    </div>
  ),
  PageHeader: ({
    title,
    subtitle,
    actions,
  }: {
    title: string;
    subtitle?: string;
    actions?: React.ReactNode;
  }) => (
    <div data-testid="page-header">
      <h1>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
      {actions}
    </div>
  ),
}));

// ── Utils mock ───────────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
  safeNum: (v: unknown) => (typeof v === "number" && isFinite(v) ? v : 0),
}));

// ── Helpers ──────────────────────────────────────────────────────────────

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

function renderPage() {
  // Dynamic import to ensure mocks are applied
  const RLLabPage = require("../page").default;
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <RLLabPage />
    </QueryClientProvider>,
  );
}

// ── Sample Data ──────────────────────────────────────────────────────────

const SAMPLE_MODEL = {
  id: 1,
  name: "Alpha Strategy",
  description: "Balanced portfolio",
  status: "ready",
  symbols: ["AAPL", "MSFT", "GOOGL"],
  reward_config: { sharpe: 0.4, sortino: 0.3, max_drawdown: 0.2, txn_cost: 0.1 },
  training_params: { total_timesteps: 100000, learning_rate: 0.0003, lookback: 60 },
  train_metrics: {
    total_return: 0.15,
    annualised_return: 0.12,
    annualised_volatility: 0.18,
    sharpe_ratio: 1.2,
    max_drawdown: -0.08,
    calmar_ratio: 1.5,
  },
  val_metrics: {
    total_return: 0.10,
    annualised_return: 0.08,
    annualised_volatility: 0.16,
    sharpe_ratio: 0.95,
    max_drawdown: -0.10,
    calmar_ratio: 0.8,
  },
  test_metrics: null,
  model_path: "/models/alpha.zip",
  deployed_portfolio_id: null,
  celery_task_id: "task-abc",
  progress_pct: 100,
  error_message: null,
  created_at: "2026-03-02T12:00:00Z",
  trained_at: "2026-03-02T12:30:00Z",
  deployed_at: null,
};

const TRAINING_MODEL = {
  ...SAMPLE_MODEL,
  id: 2,
  name: "Beta Strategy",
  status: "training",
  progress_pct: 45,
  train_metrics: null,
  val_metrics: null,
};

// ═════════════════════════════════════════════════════════════════════════
// TESTS
// ═════════════════════════════════════════════════════════════════════════

beforeEach(() => {
  jest.clearAllMocks();
  mockRlLabApi.list.mockResolvedValue([]);
});

describe("RLLabPage", () => {
  // ── Rendering ────────────────────────────────────────────────────────

  it("renders the page header", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Reinforcement Learning Lab")).toBeInTheDocument();
    });
  });

  it("renders within AuthenticatedLayout", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("authenticated-layout")).toBeInTheDocument();
    });
  });

  it("renders the create model form toggle", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Train New Model")).toBeInTheDocument();
    });
  });

  // ── Empty State ──────────────────────────────────────────────────────

  it("shows empty state when no models exist", async () => {
    mockRlLabApi.list.mockResolvedValue([]);
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByText("No models yet. Train your first RL model!"),
      ).toBeInTheDocument();
    });
  });

  // ── Models Table ─────────────────────────────────────────────────────

  it("renders models in a table", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Alpha Strategy")).toBeInTheDocument();
    });
  });

  it("shows status badges for models", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL, TRAINING_MODEL]);
    renderPage();
    await waitFor(() => {
      const badges = screen.getAllByTestId("status-badge");
      expect(badges.length).toBeGreaterThanOrEqual(2);
    });
  });

  it("shows symbol chips in model row", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
      expect(screen.getByText("MSFT")).toBeInTheDocument();
    });
  });

  it("shows validation Sharpe ratio", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("0.95")).toBeInTheDocument();
    });
  });

  // ── Create Form ──────────────────────────────────────────────────────

  it("toggles create form on click", async () => {
    renderPage();

    // Form should be collapsed initially
    await waitFor(() => {
      expect(screen.getByText("Train New Model")).toBeInTheDocument();
    });
    expect(screen.queryByTestId("model-name-input")).not.toBeInTheDocument();

    // Click to expand
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      expect(screen.getByTestId("model-name-input")).toBeInTheDocument();
    });
  });

  it("can add symbols to the form", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      expect(screen.getByTestId("symbol-input")).toBeInTheDocument();
    });

    const symbolInput = screen.getByTestId("symbol-input");
    fireEvent.change(symbolInput, { target: { value: "AAPL" } });
    fireEvent.click(screen.getByText("Add"));

    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });
  });

  it("shows reward sliders in the form", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      expect(screen.getByTestId("reward-slider-sharpe")).toBeInTheDocument();
      expect(screen.getByTestId("reward-slider-sortino")).toBeInTheDocument();
    });
  });

  it("shows training parameter sliders", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      expect(screen.getByTestId("timesteps-slider")).toBeInTheDocument();
      expect(screen.getByTestId("learning-rate-slider")).toBeInTheDocument();
      expect(screen.getByTestId("lookback-slider")).toBeInTheDocument();
    });
  });

  it("train button is disabled when fewer than 2 symbols", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      const trainBtn = screen.getByTestId("train-button");
      expect(trainBtn).toBeDisabled();
    });
  });

  it("submits create form successfully", async () => {
    mockRlLabApi.create.mockResolvedValue({
      id: 3,
      celery_task_id: "task-xyz",
      status: "pending",
    });

    renderPage();
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      expect(screen.getByTestId("model-name-input")).toBeInTheDocument();
    });

    // Fill name
    fireEvent.change(screen.getByTestId("model-name-input"), {
      target: { value: "Test Model" },
    });

    // Add 2 symbols
    const symbolInput = screen.getByTestId("symbol-input");
    fireEvent.change(symbolInput, { target: { value: "AAPL" } });
    fireEvent.click(screen.getByText("Add"));
    fireEvent.change(symbolInput, { target: { value: "MSFT" } });
    fireEvent.click(screen.getByText("Add"));

    // Submit
    const trainBtn = screen.getByTestId("train-button");
    fireEvent.click(trainBtn);

    await waitFor(() => {
      expect(mockRlLabApi.create).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Test Model",
          symbols: ["AAPL", "MSFT"],
        }),
      );
    });
  });

  it("shows error toast on create failure", async () => {
    mockRlLabApi.create.mockRejectedValue(
      Object.assign(new Error("fail"), {
        response: { data: { detail: "Insufficient credits" } },
      }),
    );

    renderPage();
    fireEvent.click(screen.getByText("Train New Model"));

    await waitFor(() => {
      expect(screen.getByTestId("model-name-input")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByTestId("model-name-input"), {
      target: { value: "Test" },
    });

    const symbolInput = screen.getByTestId("symbol-input");
    fireEvent.change(symbolInput, { target: { value: "AAPL" } });
    fireEvent.click(screen.getByText("Add"));
    fireEvent.change(symbolInput, { target: { value: "MSFT" } });
    fireEvent.click(screen.getByText("Add"));

    fireEvent.click(screen.getByTestId("train-button"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Insufficient credits");
    });
  });

  // ── Model Detail ─────────────────────────────────────────────────────

  it("opens model detail on view button click", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId(`view-btn-${SAMPLE_MODEL.id}`)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId(`view-btn-${SAMPLE_MODEL.id}`));

    await waitFor(() => {
      expect(screen.getByTestId("model-detail")).toBeInTheDocument();
    });
  });

  it("shows metrics columns in model detail", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    renderPage();

    await waitFor(() => {
      fireEvent.click(screen.getByTestId(`view-btn-${SAMPLE_MODEL.id}`));
    });

    await waitFor(() => {
      // Metrics columns render: "Train" header, "Validation" header
      // "Test" shows "No test data" since test_metrics is null
      expect(screen.getByText("Validation")).toBeInTheDocument();
      expect(screen.getByText("No test data")).toBeInTheDocument();
    });
  });

  // ── Deploy Flow ──────────────────────────────────────────────────────

  it("deploy button calls API and shows success toast", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    mockRlLabApi.deploy.mockResolvedValue({
      portfolio_id: 99,
      portfolio_name: "RL: Alpha Strategy",
      positions: [{ ticker: "AAPL", weight: 0.5, quantity: 0 }],
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId(`deploy-btn-${SAMPLE_MODEL.id}`)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId(`deploy-btn-${SAMPLE_MODEL.id}`));

    await waitFor(() => {
      expect(mockRlLabApi.deploy).toHaveBeenCalledWith(1);
      expect(mockToast.success).toHaveBeenCalledWith(
        expect.stringContaining("RL: Alpha Strategy"),
      );
    });
  });

  // ── Predict Flow ─────────────────────────────────────────────────────

  it("predict button calls API and shows weights", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    mockRlLabApi.predict.mockResolvedValue({
      weights: { AAPL: 0.4, MSFT: 0.35, GOOGL: 0.25 },
      method: "rl_ppo",
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId(`predict-btn-${SAMPLE_MODEL.id}`)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId(`predict-btn-${SAMPLE_MODEL.id}`));

    await waitFor(() => {
      expect(mockRlLabApi.predict).toHaveBeenCalledWith(1);
      expect(screen.getByTestId("prediction-result")).toBeInTheDocument();
    });
  });

  // ── Delete Flow ──────────────────────────────────────────────────────

  it("delete button calls API and removes model", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    mockRlLabApi.delete.mockResolvedValue({ detail: "Model archived", id: 1 });

    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId(`delete-btn-${SAMPLE_MODEL.id}`)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId(`delete-btn-${SAMPLE_MODEL.id}`));

    await waitFor(() => {
      expect(mockRlLabApi.delete).toHaveBeenCalledWith(1);
      expect(mockToast.success).toHaveBeenCalledWith("Model archived");
    });
  });

  // ── Error State ──────────────────────────────────────────────────────

  it("shows error state when API fails", async () => {
    mockRlLabApi.list.mockRejectedValue(new Error("Network error"));
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId("error-state")).toBeInTheDocument();
    });
  });

  // ── Loading State ────────────────────────────────────────────────────

  it("shows loading spinner while fetching", () => {
    mockRlLabApi.list.mockReturnValue(new Promise(() => {})); // Never resolves
    renderPage();
    expect(screen.getByTestId("loading-state")).toBeInTheDocument();
  });

  // ── Failed Model with Error Message ──────────────────────────────────

  it("shows error message for failed models in detail view", async () => {
    const failedModel = {
      ...SAMPLE_MODEL,
      id: 3,
      status: "failed",
      error_message: "Out of memory",
      train_metrics: null,
      val_metrics: null,
    };
    mockRlLabApi.list.mockResolvedValue([failedModel]);
    renderPage();

    await waitFor(() => {
      fireEvent.click(screen.getByTestId(`view-btn-3`));
    });

    await waitFor(() => {
      expect(screen.getByText("Out of memory")).toBeInTheDocument();
    });
  });

  // ── Training Model Progress ──────────────────────────────────────────

  it("shows training progress bar for in-progress models", async () => {
    mockRlLabApi.list.mockResolvedValue([TRAINING_MODEL]);
    mockRlLabApi.getStatus.mockResolvedValue({
      status: "training",
      progress_pct: 45,
      error_message: null,
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("Beta Strategy")).toBeInTheDocument();
    });

    // Should show progress indicator
    await waitFor(() => {
      const progressBars = screen.getAllByTestId("training-progress");
      expect(progressBars.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── Deploy Error ─────────────────────────────────────────────────────

  it("shows error toast when deploy fails", async () => {
    mockRlLabApi.list.mockResolvedValue([SAMPLE_MODEL]);
    mockRlLabApi.deploy.mockRejectedValue(
      Object.assign(new Error("fail"), {
        response: { data: { detail: "Model not ready" } },
      }),
    );

    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId(`deploy-btn-${SAMPLE_MODEL.id}`)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId(`deploy-btn-${SAMPLE_MODEL.id}`));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Model not ready");
    });
  });
});
