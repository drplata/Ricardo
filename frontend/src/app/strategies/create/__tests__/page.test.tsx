/**
 * Comprehensive tests for the Create Strategy page.
 * Covers: step 1 form, step 2 KPI selection, step 3 review, my strategies list,
 *         loading/error states, mutations (create/delete/togglePublish),
 *         KPI add/remove/update, validation, navigation, ConfirmDialog, auth redirect.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──────────────────────────────────────────────────────────────────

// Phosphor icons → lightweight proxy
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return ({ children, ...rest }: any) => (
          <span data-testid={String(prop)} {...rest}>
            {children}
          </span>
        );
      },
    }
  );
});

// next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/strategies/create",
  useSearchParams: () => new URLSearchParams(),
}));

// i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "strategy_create.title": "Create Strategy",
      };
      return map[key] || key;
    },
  }),
}));

// API & auth store
const mockKpiList = jest.fn().mockResolvedValue({ kpis: [] });
const mockCreate = jest.fn().mockResolvedValue({});
const mockStrategyList = jest.fn().mockResolvedValue({ strategies: [] });
const mockDelete = jest.fn().mockResolvedValue({});
const mockTogglePublish = jest.fn().mockResolvedValue({});
const mockPreviewBacktest = jest.fn().mockResolvedValue({});

const mockAuthState: Record<string, any> = {
  user: { id: 1, email: "t@t.com", username: "testuser", role: "user" },
  token: "tok",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  kpiApi: {
    list: (...args: any[]) => mockKpiList(...args),
  },
  customStrategyApi: {
    create: (...args: any[]) => mockCreate(...args),
    list: (...args: any[]) => mockStrategyList(...args),
    delete: (...args: any[]) => mockDelete(...args),
    togglePublish: (...args: any[]) => mockTogglePublish(...args),
    previewBacktest: (...args: any[]) => mockPreviewBacktest(...args),
  },
  useAuthStore: jest.fn((selector?: any) => (selector ? selector(mockAuthState) : mockAuthState)),
}));

// lib/utils
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// sonner
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
jest.mock("sonner", () => ({
  toast: { success: mockToastSuccess, error: mockToastError },
}));

// Components
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

let confirmDialogProps: any = {};
jest.mock("@/components/LazyConfirmDialog", () => ({
  ConfirmDialog: (props: any) => {
    confirmDialogProps = props;
    return props.open ? (
      <div data-testid="confirm-dialog">
        <span>{props.title}</span>
        <span>{props.description}</span>
        <button data-testid="confirm-btn" onClick={props.onConfirm}>
          {props.confirmLabel}
        </button>
        <button data-testid="cancel-btn" onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    ) : null;
  },
}));

import CreateStrategyPage from "../page";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <CreateStrategyPage />
    </QueryClientProvider>
  );
}

const MOCK_KPIS = [
  { id: 1, name: "P/E Ratio", key: "pe_ratio", category: "fundamental", description: "Price to earnings ratio", unit: "x", default_operator: ">", default_threshold: 15, min_value: 0, max_value: 200 },
  { id: 2, name: "ROE", key: "roe", category: "fundamental", description: "Return on equity", unit: "%", default_operator: ">", default_threshold: 10, min_value: null, max_value: null },
  { id: 3, name: "RSI", key: "rsi", category: "technical", description: "Relative strength index", unit: "", default_operator: "<", default_threshold: 70, min_value: 0, max_value: 100 },
  { id: 4, name: "Beta", key: "beta", category: "risk", description: "Beta coefficient", unit: "", default_operator: "<", default_threshold: 1.5, min_value: null, max_value: null },
  { id: 5, name: "Dividend Yield", key: "div_yield", category: "valuation", description: "Annual dividend yield", unit: "%", default_operator: ">", default_threshold: 2, min_value: 0, max_value: null },
];

const MOCK_STRATEGIES = [
  {
    id: 10,
    name: "My Value Strategy",
    slug: "my-value",
    description: "Value-based approach",
    risk_level: 4,
    time_horizon: "long",
    investment_category: "value",
    is_published: true,
    used_count: 3,
    kpi_selections: [{ kpi_name: "P/E Ratio", kpi_key: "pe_ratio", kpi_category: "fundamental", operator: ">", threshold_value: 15, priority: 1 }],
    created_at: "2025-01-01",
  },
  {
    id: 11,
    name: "Tech Growth",
    slug: "tech-growth",
    description: "",
    risk_level: 8,
    time_horizon: "medium",
    investment_category: "growth",
    is_published: false,
    used_count: 0,
    kpi_selections: [],
    created_at: "2025-02-01",
  },
];

function typeStrategyName(name = "Test Strategy") {
  const input = screen.getByPlaceholderText("e.g., My Value Hunter");
  fireEvent.change(input, { target: { value: name } });
}

function goToStep2() {
  typeStrategyName("Test Strategy");
  fireEvent.click(screen.getByText(/Next: Select KPIs/));
}

async function goToStep2WithKpis() {
  mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
  typeStrategyName("Test Strategy");
  fireEvent.click(screen.getByText(/Next: Select KPIs/));
  await waitFor(() => {
    expect(screen.getByText("P/E Ratio")).toBeInTheDocument();
  });
}

/* ── Tests ───────────────────────────────────────────────────────────────── */

describe("CreateStrategyPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAuthState.isAuthenticated = true;
    mockKpiList.mockResolvedValue({ kpis: [] });
    mockStrategyList.mockResolvedValue({ strategies: [] });
    confirmDialogProps = {};
  });

  /* ──────────────────── General Rendering ──────────────────── */

  it("renders within AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("displays the Create Strategy heading", () => {
    renderPage();
    expect(screen.getByText("Create Strategy")).toBeInTheDocument();
  });

  it("has a link back to /strategies", () => {
    renderPage();
    const link = screen.getAllByRole("link").find((l) => l.getAttribute("href") === "/strategies");
    expect(link).toBeTruthy();
  });

  it("renders My Strategies toggle button", () => {
    renderPage();
    expect(screen.getByText("My Strategies")).toBeInTheDocument();
  });

  it("renders the 3-step indicator", () => {
    renderPage();
    expect(screen.getByText("1")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  /* ──────────────────── Auth redirect ──────────────────── */

  it("redirects to /login when not authenticated after timeout", () => {
    jest.useFakeTimers();
    mockAuthState.isAuthenticated = false;
    renderPage();
    act(() => { jest.advanceTimersByTime(1100); });
    expect(mockPush).toHaveBeenCalledWith("/login");
    jest.useRealTimers();
  });

  it("does NOT redirect when authenticated", () => {
    jest.useFakeTimers();
    mockAuthState.isAuthenticated = true;
    renderPage();
    act(() => { jest.advanceTimersByTime(1100); });
    expect(mockPush).not.toHaveBeenCalled();
    jest.useRealTimers();
  });

  /* ──────────────────── Step 1: Name & Describe ──────────────────── */

  describe("Step 1 — Name & Describe", () => {
    it("renders all step 1 fields", () => {
      renderPage();
      expect(screen.getByText(/Strategy Name/)).toBeInTheDocument();
      expect(screen.getByText("Description")).toBeInTheDocument();
      expect(screen.getByText("Risk Level")).toBeInTheDocument();
      expect(screen.getByText("Time Horizon")).toBeInTheDocument();
      expect(screen.getByText("Category")).toBeInTheDocument();
    });

    it("shows name character counter starting at 0", () => {
      renderPage();
      expect(screen.getByText("0/100")).toBeInTheDocument();
    });

    it("shows description character counter starting at 0", () => {
      renderPage();
      expect(screen.getByText("0/500")).toBeInTheDocument();
    });

    it("updates name character counter on input", () => {
      renderPage();
      typeStrategyName("Hello");
      expect(screen.getByText("5/100")).toBeInTheDocument();
    });

    it("caps name at 100 characters", () => {
      renderPage();
      typeStrategyName("A".repeat(120));
      expect(screen.getByText("100/100")).toBeInTheDocument();
    });

    it("updates description character counter", () => {
      renderPage();
      const textarea = screen.getByPlaceholderText("Describe your investment approach...");
      fireEvent.change(textarea, { target: { value: "My approach" } });
      expect(screen.getByText("11/500")).toBeInTheDocument();
    });

    it("caps description at 500 characters", () => {
      renderPage();
      const textarea = screen.getByPlaceholderText("Describe your investment approach...");
      fireEvent.change(textarea, { target: { value: "B".repeat(600) } });
      expect(screen.getByText("500/500")).toBeInTheDocument();
    });

    it("Next button is disabled when name is empty", () => {
      renderPage();
      expect(screen.getByText(/Next: Select KPIs/)).toBeDisabled();
    });

    it("Next button is enabled when name is filled", () => {
      renderPage();
      typeStrategyName("My Strategy");
      expect(screen.getByText(/Next: Select KPIs/)).not.toBeDisabled();
    });

    it("Next button stays disabled with whitespace-only name", () => {
      renderPage();
      typeStrategyName("   ");
      expect(screen.getByText(/Next: Select KPIs/)).toBeDisabled();
    });

    it("renders risk level dropdown with 10 options", () => {
      renderPage();
      const select = screen.getAllByRole("combobox")[0]!;
      expect(select.querySelectorAll("option")).toHaveLength(10);
    });

    it("risk level labels: Conservative, Moderate, Aggressive", () => {
      renderPage();
      expect(screen.getByText("1 — Conservative")).toBeInTheDocument();
      expect(screen.getByText("5 — Moderate")).toBeInTheDocument();
      expect(screen.getByText("10 — Aggressive")).toBeInTheDocument();
    });

    it("renders time horizon dropdown options", () => {
      renderPage();
      expect(screen.getByText("Short-term (days–weeks)")).toBeInTheDocument();
      expect(screen.getByText("Medium-term (weeks–months)")).toBeInTheDocument();
      expect(screen.getByText("Long-term (months–years)")).toBeInTheDocument();
    });

    it("renders category dropdown with all 10 options", () => {
      renderPage();
      const selects = screen.getAllByRole("combobox");
      expect(selects[2]!.querySelectorAll("option")).toHaveLength(10);
    });

    it("changes risk level when selected", () => {
      renderPage();
      const select = screen.getAllByRole("combobox")[0]!;
      fireEvent.change(select, { target: { value: "8" } });
      expect((select as HTMLSelectElement).value).toBe("8");
    });

    it("changes time horizon when selected", () => {
      renderPage();
      const select = screen.getAllByRole("combobox")[1]!;
      fireEvent.change(select, { target: { value: "short" } });
      expect((select as HTMLSelectElement).value).toBe("short");
    });

    it("changes category when selected", () => {
      renderPage();
      const select = screen.getAllByRole("combobox")[2]!;
      fireEvent.change(select, { target: { value: "income" } });
      expect((select as HTMLSelectElement).value).toBe("income");
    });

    it("navigates to step 2 when Next is clicked", () => {
      renderPage();
      goToStep2();
      expect(screen.getByText("Select KPIs (max 4)")).toBeInTheDocument();
    });
  });

  /* ──────────────────── Step 2: Select KPIs ──────────────────── */

  describe("Step 2 — Select KPIs", () => {
    it("renders step 2 heading and description", () => {
      renderPage();
      goToStep2();
      expect(screen.getByText("Select KPIs (max 4)")).toBeInTheDocument();
      expect(screen.getByText(/Choose up to 4 Key Performance Indicators/)).toBeInTheDocument();
    });

    it("renders search input", () => {
      renderPage();
      goToStep2();
      expect(screen.getByPlaceholderText("Search KPIs...")).toBeInTheDocument();
    });

    it("renders category filter buttons including All", () => {
      renderPage();
      goToStep2();
      expect(screen.getByText("All")).toBeInTheDocument();
      expect(screen.getByText("fundamental")).toBeInTheDocument();
      expect(screen.getByText("technical")).toBeInTheDocument();
      expect(screen.getByText("risk")).toBeInTheDocument();
      expect(screen.getByText("sentiment")).toBeInTheDocument();
    });

    it("fetches KPIs when step 2 is shown", async () => {
      renderPage();
      goToStep2();
      await waitFor(() => expect(mockKpiList).toHaveBeenCalled());
    });

    it("renders KPI cards when data is loaded", async () => {
      renderPage();
      await goToStep2WithKpis();
      await waitFor(() => {
        expect(screen.getByText("P/E Ratio")).toBeInTheDocument();
        expect(screen.getByText("ROE")).toBeInTheDocument();
        expect(screen.getByText("RSI")).toBeInTheDocument();
      });
    });

    it("filters KPIs by category when filter is clicked", async () => {
      renderPage();
      await goToStep2WithKpis();
      // Use getAllByText to avoid collision with KPI category badge
      const techButtons = screen.getAllByText("technical");
      const filterBtn = techButtons.find((el) => el.tagName === "BUTTON")!;
      fireEvent.click(filterBtn);
      await waitFor(() => {
        const calls = mockKpiList.mock.calls;
        expect(calls.some((c: any[]) => c[0] === "technical")).toBe(true);
      });
    });

    it("resets category filter when All is clicked", async () => {
      renderPage();
      await goToStep2WithKpis();
      const techButtons = screen.getAllByText("technical");
      const filterBtn = techButtons.find((el) => el.tagName === "BUTTON")!;
      fireEvent.click(filterBtn);
      fireEvent.click(screen.getByText("All"));
      await waitFor(() => {
        const calls = mockKpiList.mock.calls;
        const lastCall = calls[calls.length - 1];
        expect(lastCall[0]).toBeUndefined();
      });
    });

    it("filters KPIs by search query", async () => {
      renderPage();
      await goToStep2WithKpis();
      const search = screen.getByPlaceholderText("Search KPIs...");
      fireEvent.change(search, { target: { value: "PE" } });
      await waitFor(() => {
        const calls = mockKpiList.mock.calls;
        expect(calls.some((c: any[]) => c[1] === "PE")).toBe(true);
      });
    });

    it("selects a KPI when clicked", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      expect(screen.getByText("Selected (1/4)")).toBeInTheDocument();
    });

    it("shows priority number for selected KPI", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      expect(screen.getByText("#1")).toBeInTheDocument();
    });

    it("removes a KPI when its card is clicked again", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      expect(screen.getByText("Selected (1/4)")).toBeInTheDocument();
      // Click the KPI card button to deselect
      const kpiButtons = screen.getAllByRole("button");
      const peButton = kpiButtons.find((b) => b.textContent?.includes("P/E Ratio") && b.textContent?.includes("fundamental"));
      if (peButton) fireEvent.click(peButton);
      expect(screen.queryByText("Selected (1/4)")).not.toBeInTheDocument();
    });

    it("limits KPI selection to 4 and disables unselected KPI buttons", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText("ROE"));
      fireEvent.click(screen.getByText("RSI"));
      fireEvent.click(screen.getByText("Beta"));
      expect(screen.getByText("Selected (4/4)")).toBeInTheDocument();
      // The 5th KPI button should be disabled
      const divYieldBtn = screen.getByText("Dividend Yield").closest("button")!;
      expect(divYieldBtn).toBeDisabled();
    });

    it("removes KPI via trash button in selected list", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText("ROE"));
      expect(screen.getByText("Selected (2/4)")).toBeInTheDocument();
      const trashIcons = screen.getAllByTestId("Trash");
      fireEvent.click(trashIcons[trashIcons.length - 1]!);
      await waitFor(() => {
        expect(screen.getByText("Selected (1/4)")).toBeInTheDocument();
      });
    });

    it("changes KPI operator via dropdown", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      const operatorSelect = screen.getByDisplayValue(">");
      fireEvent.change(operatorSelect, { target: { value: "<" } });
      expect((operatorSelect as HTMLSelectElement).value).toBe("<");
    });

    it("changes KPI threshold value via number input", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      const thresholdInput = screen.getByDisplayValue("15");
      fireEvent.change(thresholdInput, { target: { value: "25" } });
      expect((thresholdInput as HTMLInputElement).value).toBe("25");
    });

    it("shows upper bound input when between operator is selected", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      const operatorSelect = screen.getByDisplayValue(">");
      fireEvent.change(operatorSelect, { target: { value: "between" } });
      expect(screen.getByText("to")).toBeInTheDocument();
    });

    it("Next: Review button is disabled without any KPIs", () => {
      renderPage();
      goToStep2();
      expect(screen.getByText(/Next: Review/)).toBeDisabled();
    });

    it("Next: Review button is enabled with at least 1 KPI", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      expect(screen.getByText(/Next: Review/)).not.toBeDisabled();
    });

    it("Back button returns to step 1", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText(/Back/));
      expect(screen.getByText("Name & Describe Your Strategy")).toBeInTheDocument();
    });

    it("navigates to step 3 when Next: Review is clicked", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText(/Next: Review/));
      expect(screen.getByText("Review & Save")).toBeInTheDocument();
    });

    it("re-numbers priorities when a middle KPI is removed", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText("ROE"));
      fireEvent.click(screen.getByText("RSI"));
      expect(screen.getByText("#3")).toBeInTheDocument();
      // Remove the 2nd KPI via its trash
      const selectedArea = screen.getByText("Selected (3/4)").closest("div")!;
      const trashButtons = selectedArea.querySelectorAll("[data-testid='Trash']");
      fireEvent.click(trashButtons[1]!);
      expect(screen.queryByText("#3")).not.toBeInTheDocument();
      expect(screen.getByText("#1")).toBeInTheDocument();
      expect(screen.getByText("#2")).toBeInTheDocument();
    });

    it("displays KPI description and default values", async () => {
      renderPage();
      await goToStep2WithKpis();
      expect(screen.getByText("Price to earnings ratio")).toBeInTheDocument();
      expect(screen.getByText("Default: > 15 (x)")).toBeInTheDocument();
    });

    it("shows KPI unit in selected area", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      expect(screen.getByText("(x)")).toBeInTheDocument();
    });

    it("shows operator labels including Between and ≥", async () => {
      renderPage();
      await goToStep2WithKpis();
      fireEvent.click(screen.getByText("P/E Ratio"));
      const operatorSelect = screen.getByDisplayValue(">");
      const options = operatorSelect.querySelectorAll("option");
      const labels = Array.from(options).map((o) => o.textContent);
      expect(labels).toContain("Between");
      expect(labels).toContain("≥");
      expect(labels).toContain("≤");
      expect(labels).toContain("=");
    });
  });

  /* ──────────────────── Step 3: Review & Save ──────────────────── */

  describe("Step 3 — Review & Save", () => {
    function goToStep3() {
      mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
      typeStrategyName("My Review Strategy");
      const desc = screen.getByPlaceholderText("Describe your investment approach...");
      fireEvent.change(desc, { target: { value: "A test description" } });
      fireEvent.click(screen.getByText(/Next: Select KPIs/));
    }

    async function goToStep3Full() {
      renderPage();
      goToStep3();
      await waitFor(() => expect(screen.getByText("P/E Ratio")).toBeInTheDocument());
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText(/Next: Review/));
    }

    it("renders review heading", async () => {
      await goToStep3Full();
      expect(screen.getByText("Review & Save")).toBeInTheDocument();
    });

    it("displays strategy name in review", async () => {
      await goToStep3Full();
      expect(screen.getByText("My Review Strategy")).toBeInTheDocument();
    });

    it("displays strategy description in review", async () => {
      await goToStep3Full();
      expect(screen.getByText("A test description")).toBeInTheDocument();
    });

    it("displays risk level, time horizon, and category badges", async () => {
      await goToStep3Full();
      expect(screen.getByText("Risk: 5/10")).toBeInTheDocument();
      expect(screen.getByText("medium")).toBeInTheDocument();
    });

    it("displays selected KPI criteria", async () => {
      await goToStep3Full();
      expect(screen.getByText("KPI Criteria")).toBeInTheDocument();
    });

    it("shows between range format for between operator", async () => {
      renderPage();
      goToStep3();
      await waitFor(() => expect(screen.getByText("P/E Ratio")).toBeInTheDocument());
      fireEvent.click(screen.getByText("P/E Ratio"));
      const operatorSelect = screen.getByDisplayValue(">");
      fireEvent.change(operatorSelect, { target: { value: "between" } });
      const upperInputs = screen.getAllByRole("spinbutton");
      fireEvent.change(upperInputs[upperInputs.length - 1]!, { target: { value: "30" } });
      fireEvent.click(screen.getByText(/Next: Review/));
      expect(screen.getByText(/15 – 30/)).toBeInTheDocument();
    });

    it("renders Private and Published visibility toggles", async () => {
      await goToStep3Full();
      expect(screen.getByText("Private")).toBeInTheDocument();
      expect(screen.getByText("Published")).toBeInTheDocument();
    });

    it("defaults to Private visibility", async () => {
      await goToStep3Full();
      const privateBtn = screen.getByText("Private").closest("button")!;
      expect(privateBtn.className).toContain("bg-muted");
    });

    it("toggles to Published visibility", async () => {
      await goToStep3Full();
      fireEvent.click(screen.getByText("Published"));
      const publishedBtn = screen.getByText("Published").closest("button")!;
      expect(publishedBtn.className).toContain("bg-green-600");
    });

    it("shows credit cost text", async () => {
      await goToStep3Full();
      expect(screen.getByText("5 credits")).toBeInTheDocument();
    });

    it("Back button returns to step 2", async () => {
      await goToStep3Full();
      // Use getAllByText to avoid collision with "Preview Backtest" text
      const backElements = screen.getAllByText(/Back/);
      const backBtn = backElements.find((el) => el.closest("button") && !el.textContent?.includes("Backtest"))!;
      fireEvent.click(backBtn.closest("button")!);
      expect(screen.getByText("Select KPIs (max 4)")).toBeInTheDocument();
    });

    it("calls create mutation on Save Strategy click", async () => {
      await goToStep3Full();
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(mockCreate).toHaveBeenCalled();
        const firstArg = mockCreate.mock.calls[0][0];
        expect(firstArg).toMatchObject({
          name: "My Review Strategy",
          description: "A test description",
          risk_level: 5,
          time_horizon: "medium",
          investment_category: "growth",
          is_published: false,
        });
        expect(firstArg.kpi_selections).toEqual(
          expect.arrayContaining([
            expect.objectContaining({ kpi_id: 1, operator: ">", threshold_value: 15 }),
          ])
        );
      });
    });

    it("shows toast success and navigates on successful create", async () => {
      mockCreate.mockResolvedValue({});
      await goToStep3Full();
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("Strategy created successfully!");
        expect(mockPush).toHaveBeenCalledWith("/strategies");
      });
    });

    it("shows error toast on create failure with detail", async () => {
      mockCreate.mockRejectedValue({ response: { data: { detail: "Insufficient credits" } } });
      await goToStep3Full();
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("Insufficient credits");
      });
    });

    it("shows generic error toast when no detail in error", async () => {
      mockCreate.mockRejectedValue({ message: "Network error" });
      await goToStep3Full();
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("Failed to create strategy");
      });
    });

    it("shows 'Saving...' text while mutation is pending", async () => {
      mockCreate.mockReturnValue(new Promise(() => {}));
      await goToStep3Full();
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(screen.getByText("Saving...")).toBeInTheDocument();
      });
    });

    it("disables Save button while mutation is pending", async () => {
      mockCreate.mockReturnValue(new Promise(() => {}));
      await goToStep3Full();
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        const saveBtn = screen.getByText("Saving...").closest("button")!;
        expect(saveBtn).toBeDisabled();
      });
    });

    it("submits with is_published true when Published is toggled", async () => {
      await goToStep3Full();
      fireEvent.click(screen.getByText("Published"));
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(mockCreate).toHaveBeenCalled();
        expect(mockCreate.mock.calls[0][0].is_published).toBe(true);
      });
    });

    it("submits without description when description is empty", async () => {
      renderPage();
      mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
      typeStrategyName("No Desc Strategy");
      fireEvent.click(screen.getByText(/Next: Select KPIs/));
      await waitFor(() => expect(screen.getByText("P/E Ratio")).toBeInTheDocument());
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText(/Next: Review/));
      fireEvent.click(screen.getByText(/Save Strategy/));
      await waitFor(() => {
        expect(mockCreate).toHaveBeenCalled();
        expect(mockCreate.mock.calls[0][0].description).toBeUndefined();
      });
    });

    it("review shows non-between operator format", async () => {
      await goToStep3Full();
      // Default operator is >, threshold is 15
      expect(screen.getByText(/> 15/)).toBeInTheDocument();
    });
  });

  /* ──────────────────── My Strategies View ──────────────────── */

  describe("My Strategies", () => {
    it("toggles to My Strategies view when button is clicked", () => {
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      expect(screen.getByText("My Custom Strategies")).toBeInTheDocument();
    });

    it("shows empty state when no strategies exist", async () => {
      mockStrategyList.mockResolvedValue({ strategies: [] });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByText("No custom strategies yet")).toBeInTheDocument();
        expect(screen.getByText("Create your first strategy to get started!")).toBeInTheDocument();
      });
    });

    it("has Create Strategy button in empty state", async () => {
      mockStrategyList.mockResolvedValue({ strategies: [] });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByRole("button", { name: "Create Strategy" })).toBeInTheDocument();
      });
    });

    it("clicking Create Strategy in empty state switches back to create", async () => {
      mockStrategyList.mockResolvedValue({ strategies: [] });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("No custom strategies yet"));
      fireEvent.click(screen.getByRole("button", { name: "Create Strategy" }));
      expect(screen.getByText("Name & Describe Your Strategy")).toBeInTheDocument();
    });

    it("shows Create New button when viewing my strategies", () => {
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      expect(screen.getByText("Create New")).toBeInTheDocument();
    });

    it("clicking Create New switches back to create form", () => {
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      fireEvent.click(screen.getByText("Create New"));
      expect(screen.getByText("Name & Describe Your Strategy")).toBeInTheDocument();
    });

    it("renders strategy list when strategies exist", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByText("My Value Strategy")).toBeInTheDocument();
        expect(screen.getByText("Tech Growth")).toBeInTheDocument();
      });
    });

    it("shows strategy details (description, risk, horizon, KPI count, users)", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByText("Value-based approach")).toBeInTheDocument();
        expect(screen.getByText("Risk: 4/10")).toBeInTheDocument();
        expect(screen.getByText("long")).toBeInTheDocument();
        expect(screen.getByText("1 KPIs")).toBeInTheDocument();
        expect(screen.getByText("3 users")).toBeInTheDocument();
      });
    });

    it("shows 'No description' for strategy with empty description", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByText("No description")).toBeInTheDocument();
      });
    });

    it("shows Published badge for published strategies", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByText("Published")).toBeInTheDocument();
      });
    });

    it("shows category badge for each strategy", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => {
        expect(screen.getByText("value")).toBeInTheDocument();
      });
    });

    it("toggles publish when EyeSlash is clicked on published strategy", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("My Value Strategy"));
      const eyeSlashIcons = screen.getAllByTestId("EyeSlash");
      fireEvent.click(eyeSlashIcons[0]!);
      await waitFor(() => {
        expect(mockTogglePublish).toHaveBeenCalledWith(10);
      });
    });

    it("toggles publish when Eye is clicked on unpublished strategy", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("Tech Growth"));
      const eyeIcons = screen.getAllByTestId("Eye");
      fireEvent.click(eyeIcons[0]!);
      await waitFor(() => {
        expect(mockTogglePublish).toHaveBeenCalledWith(11);
      });
    });

    it("opens confirm dialog when delete button is clicked", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("My Value Strategy"));
      const trashButtons = screen.getAllByTestId("Trash");
      fireEvent.click(trashButtons[0]!);
      expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument();
      expect(screen.getByText("Delete Strategy")).toBeInTheDocument();
    });

    it("calls delete mutation when confirm dialog is confirmed", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("My Value Strategy"));
      const trashButtons = screen.getAllByTestId("Trash");
      fireEvent.click(trashButtons[0]!);
      fireEvent.click(screen.getByTestId("confirm-btn"));
      await waitFor(() => {
        expect(mockDelete).toHaveBeenCalledWith(10);
      });
    });

    it("closes confirm dialog when cancel is clicked", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("My Value Strategy"));
      const trashButtons = screen.getAllByTestId("Trash");
      fireEvent.click(trashButtons[0]!);
      expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument();
      fireEvent.click(screen.getByTestId("cancel-btn"));
      expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument();
    });

    it("shows delete success toast", async () => {
      mockDelete.mockResolvedValue({});
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("My Value Strategy"));
      const trashButtons = screen.getAllByTestId("Trash");
      fireEvent.click(trashButtons[0]!);
      fireEvent.click(screen.getByTestId("confirm-btn"));
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("Strategy deleted");
      });
    });

    it("confirm dialog has danger variant and correct description", async () => {
      mockStrategyList.mockResolvedValue({ strategies: MOCK_STRATEGIES });
      renderPage();
      fireEvent.click(screen.getByText("My Strategies"));
      await waitFor(() => screen.getByText("My Value Strategy"));
      const trashButtons = screen.getAllByTestId("Trash");
      fireEvent.click(trashButtons[0]!);
      expect(confirmDialogProps.variant).toBe("danger");
      expect(confirmDialogProps.confirmLabel).toBe("Delete");
    });
  });

  /* ──────────────────── Full wizard flow ──────────────────── */

  describe("Full wizard flow", () => {
    it("completes entire flow: step 1 → 2 → 3 → submit", async () => {
      mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
      mockCreate.mockResolvedValue({});
      renderPage();

      // Step 1
      typeStrategyName("Full Flow Strategy");
      const desc = screen.getByPlaceholderText("Describe your investment approach...");
      fireEvent.change(desc, { target: { value: "End-to-end test" } });
      const riskSelect = screen.getAllByRole("combobox")[0]!;
      fireEvent.change(riskSelect, { target: { value: "7" } });
      const horizonSelect = screen.getAllByRole("combobox")[1]!;
      fireEvent.change(horizonSelect, { target: { value: "long" } });
      fireEvent.click(screen.getByText(/Next: Select KPIs/));

      // Step 2
      await waitFor(() => expect(screen.getByText("P/E Ratio")).toBeInTheDocument());
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText("ROE"));
      expect(screen.getByText("Selected (2/4)")).toBeInTheDocument();
      fireEvent.click(screen.getByText(/Next: Review/));

      // Step 3
      expect(screen.getByText("Review & Save")).toBeInTheDocument();
      expect(screen.getByText("Full Flow Strategy")).toBeInTheDocument();
      expect(screen.getByText("End-to-end test")).toBeInTheDocument();
      expect(screen.getByText("Risk: 7/10")).toBeInTheDocument();

      fireEvent.click(screen.getByText("Published"));
      fireEvent.click(screen.getByText(/Save Strategy/));

      await waitFor(() => {
        expect(mockCreate).toHaveBeenCalled();
        const arg = mockCreate.mock.calls[0][0];
        expect(arg).toMatchObject({
          name: "Full Flow Strategy",
          description: "End-to-end test",
          risk_level: 7,
          time_horizon: "long",
          is_published: true,
        });
        expect(arg.kpi_selections).toEqual(
          expect.arrayContaining([
            expect.objectContaining({ kpi_id: 1 }),
            expect.objectContaining({ kpi_id: 2 }),
          ])
        );
        expect(mockToastSuccess).toHaveBeenCalledWith("Strategy created successfully!");
        expect(mockPush).toHaveBeenCalledWith("/strategies");
      });
    });

    it("navigates back and forth between steps without losing data", async () => {
      mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
      renderPage();

      // Step 1
      typeStrategyName("Persistent Strategy");
      fireEvent.click(screen.getByText(/Next: Select KPIs/));

      // Step 2
      await waitFor(() => expect(screen.getByText("P/E Ratio")).toBeInTheDocument());
      fireEvent.click(screen.getByText("P/E Ratio"));

      // Go back to step 1
      fireEvent.click(screen.getByText(/Back/));
      const nameInput = screen.getByPlaceholderText("e.g., My Value Hunter") as HTMLInputElement;
      expect(nameInput.value).toBe("Persistent Strategy");

      // Go forward again
      fireEvent.click(screen.getByText(/Next: Select KPIs/));
      expect(screen.getByText("Selected (1/4)")).toBeInTheDocument();
    });

    it("step indicator shows green checkmark for completed steps", async () => {
      mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
      renderPage();
      typeStrategyName("Step Indicator Test");
      fireEvent.click(screen.getByText(/Next: Select KPIs/));

      // Step 1 should now have a Check icon (completed), step 2 should be active
      const checkIcons = screen.getAllByTestId("Check");
      expect(checkIcons.length).toBeGreaterThanOrEqual(1);
    });
  });

  /* ──────────────────── Preview Backtest ──────────────────── */

  describe("Preview Backtest (Step 3)", () => {
    async function goToStep3WithPreview() {
      mockKpiList.mockResolvedValue({ kpis: MOCK_KPIS });
      renderPage();
      typeStrategyName("Preview Strategy");
      fireEvent.click(screen.getByText(/Next: Select KPIs/));
      await waitFor(() => expect(screen.getByText("P/E Ratio")).toBeInTheDocument());
      fireEvent.click(screen.getByText("P/E Ratio"));
      fireEvent.click(screen.getByText(/Next: Review/));
    }

    it("renders the preview backtest section on step 3", async () => {
      await goToStep3WithPreview();
      expect(screen.getByText("Preview Backtest")).toBeInTheDocument();
      expect(screen.getByTestId("preview-backtest-btn")).toBeInTheDocument();
    });

    it("shows 'Run Preview' text on the button", async () => {
      await goToStep3WithPreview();
      expect(screen.getByText("Run Preview")).toBeInTheDocument();
    });

    it("calls previewBacktest API when Run Preview is clicked", async () => {
      mockPreviewBacktest.mockResolvedValue({
        strategy_name: "Preview Strategy",
        category: "growth",
        results: { total_return_percent: 12.5, sharpe_ratio: 1.2, max_drawdown: -8.3, volatility: 15.1 },
      });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(mockPreviewBacktest).toHaveBeenCalledWith(
          expect.objectContaining({
            name: "Preview Strategy",
            investment_category: "growth",
            kpi_selections: expect.arrayContaining([
              expect.objectContaining({ kpi_id: 1, operator: ">" }),
            ]),
          })
        );
      });
    });

    it("shows 'Running...' text while preview is pending", async () => {
      mockPreviewBacktest.mockReturnValue(new Promise(() => {}));
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(screen.getByText("Running...")).toBeInTheDocument();
      });
    });

    it("disables button while preview is pending", async () => {
      mockPreviewBacktest.mockReturnValue(new Promise(() => {}));
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(screen.getByTestId("preview-backtest-btn")).toBeDisabled();
      });
    });

    it("displays preview results after successful backtest", async () => {
      mockPreviewBacktest.mockResolvedValue({
        strategy_name: "Preview Strategy",
        category: "growth",
        results: { total_return_percent: 12.5, sharpe_ratio: 1.23, max_drawdown: -8.3, volatility: 15.1 },
      });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(screen.getByTestId("preview-results")).toBeInTheDocument();
        expect(screen.getByText("Total Return")).toBeInTheDocument();
        expect(screen.getByText("12.5%")).toBeInTheDocument();
        expect(screen.getByText("Sharpe Ratio")).toBeInTheDocument();
        expect(screen.getByText("1.23")).toBeInTheDocument();
        expect(screen.getByText("Max Drawdown")).toBeInTheDocument();
        expect(screen.getByText("-8.3%")).toBeInTheDocument();
        expect(screen.getByText("Volatility")).toBeInTheDocument();
        expect(screen.getByText("15.1%")).toBeInTheDocument();
      });
    });

    it("shows success toast on preview completion", async () => {
      mockPreviewBacktest.mockResolvedValue({
        strategy_name: "Preview Strategy",
        category: "growth",
        results: { total_return_percent: 5, sharpe_ratio: 0.8, max_drawdown: -3, volatility: 10 },
      });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("Backtest preview ready!");
      });
    });

    it("shows error toast when preview fails", async () => {
      mockPreviewBacktest.mockRejectedValue({
        response: { data: { detail: "Not enough data" } },
      });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("Not enough data");
      });
    });

    it("shows generic error toast when no detail in error", async () => {
      mockPreviewBacktest.mockRejectedValue({ message: "Network error" });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("Preview failed");
      });
    });

    it("shows preview disclaimer text", async () => {
      mockPreviewBacktest.mockResolvedValue({
        strategy_name: "Preview Strategy",
        category: "growth",
        results: { total_return_percent: 5, sharpe_ratio: 0.8, max_drawdown: -3, volatility: 10 },
      });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        expect(screen.getByText(/Actual results may vary/)).toBeInTheDocument();
      });
    });

    it("uses green color for positive returns and red for negative", async () => {
      mockPreviewBacktest.mockResolvedValue({
        strategy_name: "Preview Strategy",
        category: "growth",
        results: { total_return_percent: -5.2, sharpe_ratio: 0.3, max_drawdown: -12, volatility: 20 },
      });
      await goToStep3WithPreview();
      fireEvent.click(screen.getByTestId("preview-backtest-btn"));
      await waitFor(() => {
        const returnEl = screen.getByText("-5.2%");
        expect(returnEl.className).toContain("text-red-400");
      });
    });
  });
});
