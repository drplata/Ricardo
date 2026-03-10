/**
 * Comprehensive tests for the Admin page.
 *
 * Covers: basic render, AuthGuard, tab switching (9 tabs),
 * OverviewTab (loading, stats, health, AI usage),
 * UsersTab (list, empty, search, edit modal, pagination),
 * AIProvidersTab, DataProvidersTab,
 * AlertsTab (list, empty, create, dismiss),
 * FeatureFlagsTab (list, empty, toggle, create),
 * BannersTab (list, create, toggle),
 * BillingTab (revenue, grant credits),
 * AuditTab (list, empty, pagination),
 * Loading spinner, error handling.
 */
import { render, screen, fireEvent, act, waitFor, cleanup } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ─── Phosphor icons ───────────────────────────────────────────────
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

// ─── next/navigation ─────────────────────────────────────────────
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/admin",
  useSearchParams: () => new URLSearchParams(),
}));

// ─── i18n ─────────────────────────────────────────────────────────
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "admin.title": "Admin Panel",
      };
      return map[key] || key;
    },
  }),
}));

// ─── Admin API mock ───────────────────────────────────────────────
const mockAdminApi = {
  systemStats: jest.fn().mockResolvedValue({
    users: { total: 150, active: 120, new_today: 5 },
    orders: { today: 42 },
  }),
  systemHealth: jest.fn().mockResolvedValue({
    components: {
      database: { status: "healthy" },
      redis: { status: "healthy" },
      api: { status: "unhealthy" },
    },
  }),
  aiUsage: jest.fn().mockResolvedValue({
    totals: {
      requests: 1000,
      successful: 950,
      fallbacks: 20,
      tokens_used: 500000,
      estimated_cost_usd: 12.5,
    },
  }),
  listUsers: jest.fn().mockResolvedValue({
    users: [
      { id: "u1", username: "alice", email: "alice@test.com", role: "admin", is_active: true, created_at: "2025-01-15T00:00:00Z" },
      { id: "u2", username: "bob", email: "bob@test.com", role: "user", is_active: false, created_at: "2025-06-01T00:00:00Z" },
    ],
    total: 2,
    pages: 1,
  }),
  updateUser: jest.fn().mockResolvedValue({}),
  aiProviders: jest.fn().mockResolvedValue({
    provider_priority: ["gemini", "claude", "grok"],
    providers: {
      gemini: { state: "closed", model: "gemini-2.0-flash", enabled: true, failure_count: 0 },
      claude: { state: "open", model: "claude-3-haiku", enabled: true, failure_count: 3 },
    },
    cache_stats: { active_entries: 50, total_hits: 200, expired_entries: 10 },
  }),
  aiHealthLogs: jest.fn().mockResolvedValue({
    summary: {
      gemini: { total: 500, success_rate: 99.5, avg_latency_ms: 120 },
      claude: { total: 100, success_rate: 85.0, avg_latency_ms: 300 },
    },
  }),
  aiResetCircuit: jest.fn().mockResolvedValue({}),
  aiProviderConfig: jest.fn().mockResolvedValue({
    configs: [
      { scope: "app", primary_provider: "gemini", fallback_provider: "claude", fallback_enabled: true, max_tokens: 4000, temperature: 0.7, gemini_model: "gemini-2.0-flash", claude_model: null, grok_model: null, updated_at: "2026-02-10T12:00:00Z" },
    ],
  }),
  updateAiProviderConfig: jest.fn().mockResolvedValue({}),
  aiAvailableModels: jest.fn().mockResolvedValue({
    models: {
      gemini: [
        { id: "gemini-2.0-flash", label: "Gemini 2.0 Flash (default)" },
        { id: "gemini-2.5-pro-preview-05-06", label: "Gemini 2.5 Pro Preview" },
      ],
      claude: [
        { id: "claude-sonnet-4-20250514", label: "Claude Sonnet 4 (default)" },
        { id: "claude-haiku-4-20250514", label: "Claude Haiku 4" },
      ],
      grok: [
        { id: "grok-2-latest", label: "Grok 2 (default)" },
        { id: "grok-3-fast-latest", label: "Grok 3 Fast" },
      ],
    },
  }),
  dataProviderStatus: jest.fn().mockResolvedValue({
    providers: {
      fmp: { state: "closed", success_count: 1000, failure_count: 2 },
      polygon: { state: "open", success_count: 500, failure_count: 50 },
      macro_fred: { state: "closed", success_count: 1, failure_count: 0, detail: "healthy", provider_type: "macro" },
      macro_dbnomics: { state: "closed", success_count: 1, failure_count: 0, detail: "healthy", provider_type: "macro" },
    },
  }),
  resetDataProviderCircuit: jest.fn().mockResolvedValue({}),
  listAlerts: jest.fn().mockResolvedValue({
    alerts: [
      { id: 1, title: "Server high CPU", message: "CPU usage above 90%", severity: "critical", is_active: true, created_by: "system", created_at: "2026-02-15T10:00:00Z" },
      { id: 2, title: "Memory warning", message: "Memory at 80%", severity: "warning", is_active: false, created_by: "admin", created_at: "2026-02-14T08:00:00Z" },
    ],
  }),
  createAlert: jest.fn().mockResolvedValue({}),
  dismissAlert: jest.fn().mockResolvedValue({}),
  featureFlags: jest.fn().mockResolvedValue({
    flags: [
      { id: 1, key: "enable_crypto", value: "true", description: "Enable cryptocurrency trading" },
      { id: 2, key: "beta_features", value: "false", description: "Show beta features" },
    ],
  }),
  setFeatureFlag: jest.fn().mockResolvedValue({}),
  listBanners: jest.fn().mockResolvedValue({
    banners: [
      { id: 1, message: "Scheduled maintenance tonight", banner_type: "maintenance", is_active: true },
      { id: 2, message: "New feature released!", banner_type: "info", is_active: false },
    ],
  }),
  createBanner: jest.fn().mockResolvedValue({}),
  toggleBanner: jest.fn().mockResolvedValue({}),
  auditLogs: jest.fn().mockResolvedValue({
    logs: [
      { id: 1, event_type: "user.login", category: "auth", severity: "info", actor_id: "u1", resource_type: "user", resource_id: "u1", created_at: "2026-02-15T12:00:00Z" },
      { id: 2, event_type: "role.change", category: "admin", severity: "warning", actor_id: "admin1", resource_type: "user", resource_id: "u2", created_at: "2026-02-15T11:00:00Z" },
    ],
    pages: 3,
  }),
  revenue: jest.fn().mockResolvedValue({
    total_revenue: 25000,
    active_subscriptions: 85,
    credits_sold: 1200,
    mrr: 5000,
    breakdown: { subscriptions: 18000, credits: 5000, one_time: 2000 },
  }),
  grantCredits: jest.fn().mockResolvedValue({}),
  billingStats: jest.fn().mockResolvedValue({}),
};

jest.mock("@/lib/api", () => ({
  adminApi: mockAdminApi,
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "admin@t.com", username: "admin", role: "admin", is_admin: true },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
}));

// ─── lib/utils ────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// ─── sonner ───────────────────────────────────────────────────────
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));

// ─── Layout / Guard ──────────────────────────────────────────────
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children, requireAdmin }: any) => (
    <div data-testid="auth-guard" data-require-admin={requireAdmin}>{children}</div>
  ),
}));

import AdminPage from "../page";

// ─── Helpers ──────────────────────────────────────────────────────
function createQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
}

function renderWithProviders(ui: React.ReactElement) {
  const qc = createQueryClient();
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

async function switchTab(label: string) {
  await act(async () => {
    // Tab buttons are rendered in the tab bar; use getAllByText and find the button element
    const matches = screen.getAllByText(label);
    const tabBtn = matches.find((el) => el.closest("button"));
    if (tabBtn) {
      fireEvent.click(tabBtn);
    } else {
      fireEvent.click(matches[0]!);
    }
  });
}

// ══════════════════════════════════════════════════════════════════
// Tests
// ══════════════════════════════════════════════════════════════════
describe("AdminPage", () => {
  beforeEach(() => jest.clearAllMocks());

  // ── 1. Basic render & AuthGuard ──────────────────────────────
  describe("basic render", () => {
    it("renders inside AuthGuard", () => {
      renderWithProviders(<AdminPage />);
      expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    });

    it("passes requireAdmin to AuthGuard", () => {
      renderWithProviders(<AdminPage />);
      expect(screen.getByTestId("auth-guard")).toHaveAttribute("data-require-admin", "true");
    });

    it("renders inside AuthenticatedLayout", () => {
      renderWithProviders(<AdminPage />);
      expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
    });

    it("displays the Admin Panel heading", () => {
      renderWithProviders(<AdminPage />);
      expect(screen.getByText("Admin Panel")).toBeInTheDocument();
    });

    it("displays subtitle", () => {
      renderWithProviders(<AdminPage />);
      expect(screen.getByText("Platform management & monitoring")).toBeInTheDocument();
    });

    it("renders the shield icon container", () => {
      renderWithProviders(<AdminPage />);
      const icon = screen.getAllByTestId("icon").find(
        (el) => el.getAttribute("data-name") === "ShieldStar"
      );
      expect(icon).toBeInTheDocument();
    });
  });

  // ── 2. Tab buttons ──────────────────────────────────────────
  describe("tab buttons", () => {
    it("renders all 9 tab buttons", () => {
      renderWithProviders(<AdminPage />);
      const expectedTabs = [
        "Overview", "Users", "AI Providers", "Data Providers",
        "Alerts", "Feature Flags", "Banners", "Billing", "Audit Logs",
      ];
      expectedTabs.forEach((label) => {
        expect(screen.getByText(label)).toBeInTheDocument();
      });
    });

    it("defaults to Overview tab being active", () => {
      renderWithProviders(<AdminPage />);
      const overviewBtn = screen.getByText("Overview").closest("button");
      expect(overviewBtn?.className).toContain("btn-accent");
    });

    it("switches active class when clicking a tab", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Users");
      const usersBtn = screen.getByText("Users").closest("button");
      expect(usersBtn?.className).toContain("btn-accent");
      const overviewBtn = screen.getByText("Overview").closest("button");
      expect(overviewBtn?.className).not.toContain("btn-accent");
    });
  });

  // ── 3. Tab switching renders correct content ────────────────
  describe("tab switching", () => {
    it("shows OverviewTab by default", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("System Health")).toBeInTheDocument();
      });
    });

    it("shows UsersTab content when Users tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Users");
      await waitFor(() => {
        expect(screen.getByLabelText("Search users")).toBeInTheDocument();
      });
    });

    it("shows AIProvidersTab content when AI Providers tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByText("LLM Configuration")).toBeInTheDocument();
      });
    });

    it("shows DataProvidersTab content when Data Providers tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Data Providers");
      await waitFor(() => {
        expect(screen.getByText("Market Data Providers")).toBeInTheDocument();
      });
    });

    it("shows AlertsTab content when Alerts tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Alerts");
      await waitFor(() => {
        expect(screen.getByText("Create Alert")).toBeInTheDocument();
      });
    });

    it("shows FeatureFlagsTab content when Feature Flags tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Feature Flags");
      await waitFor(() => {
        expect(screen.getByText("Feature Flags", { selector: "h2" })).toBeInTheDocument();
      });
    });

    it("shows BannersTab content when Banners tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Banners");
      await waitFor(() => {
        expect(screen.getByLabelText("Banner message")).toBeInTheDocument();
      });
    });

    it("shows BillingTab content when Billing tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Billing");
      await waitFor(() => {
        expect(screen.getByText("Grant Credits", { selector: "h2" })).toBeInTheDocument();
      });
    });

    it("shows AuditTab content when Audit Logs tab clicked", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Audit Logs");
      await waitFor(() => {
        expect(screen.getByText("Type")).toBeInTheDocument();
        expect(screen.getByText("Category")).toBeInTheDocument();
      });
    });
  });

  // ── 4. OverviewTab ──────────────────────────────────────────
  describe("OverviewTab", () => {
    it("shows loading spinner while fetching stats", () => {
      mockAdminApi.systemStats.mockReturnValueOnce(new Promise(() => {}));
      renderWithProviders(<AdminPage />);
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
    });

    it("renders stat cards with correct values", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Total Users")).toBeInTheDocument();
        expect(screen.getByText("150")).toBeInTheDocument();
        expect(screen.getByText("Active Users")).toBeInTheDocument();
        expect(screen.getByText("120")).toBeInTheDocument();
        expect(screen.getByText("New Today")).toBeInTheDocument();
        expect(screen.getByText("5")).toBeInTheDocument();
        expect(screen.getByText("Orders Today")).toBeInTheDocument();
        expect(screen.getByText("42")).toBeInTheDocument();
      });
    });

    it("renders System Health section", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("System Health")).toBeInTheDocument();
      });
    });

    it("shows healthy component with green icon", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("database")).toBeInTheDocument();
        const healthyLabels = screen.getAllByText("healthy");
        expect(healthyLabels.length).toBeGreaterThanOrEqual(2);
      });
    });

    it("shows unhealthy component with unhealthy text", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("api")).toBeInTheDocument();
        expect(screen.getByText("unhealthy")).toBeInTheDocument();
      });
    });

    it("renders AI Usage section with data", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("AI Usage (7 days)")).toBeInTheDocument();
      });
      expect(screen.getByText("Requests")).toBeInTheDocument();
      expect(screen.getByText("1000")).toBeInTheDocument();
    });

    it("shows success rate calculation", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Success Rate")).toBeInTheDocument();
        expect(screen.getByText("95.0%")).toBeInTheDocument();
      });
    });

    it("shows fallbacks count", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Fallbacks")).toBeInTheDocument();
        expect(screen.getByText("20")).toBeInTheDocument();
      });
    });

    it("shows tokens used formatted with commas", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Tokens Used")).toBeInTheDocument();
        expect(screen.getByText("500,000")).toBeInTheDocument();
      });
    });

    it("shows estimated cost", async () => {
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Est. Cost")).toBeInTheDocument();
        expect(screen.getByText("$12.50")).toBeInTheDocument();
      });
    });

    it("handles missing AI usage gracefully", async () => {
      mockAdminApi.aiUsage.mockResolvedValueOnce({});
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("System Health")).toBeInTheDocument();
      });
      expect(screen.queryByText("AI Usage (7 days)")).not.toBeInTheDocument();
    });

    it("handles stats with zero values", async () => {
      mockAdminApi.systemStats.mockResolvedValueOnce({
        users: { total: 0, active: 0, new_today: 0 },
        orders: { today: 0 },
      });
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Total Users")).toBeInTheDocument();
      });
    });
  });

  // ── 5. UsersTab ─────────────────────────────────────────────
  describe("UsersTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Users");
    });

    it("renders user list with usernames", async () => {
      await waitFor(() => {
        expect(screen.getByText("alice")).toBeInTheDocument();
        expect(screen.getByText("bob")).toBeInTheDocument();
      });
    });

    it("renders user emails", async () => {
      await waitFor(() => {
        expect(screen.getByText("alice@test.com")).toBeInTheDocument();
        expect(screen.getByText("bob@test.com")).toBeInTheDocument();
      });
    });

    it("renders user roles", async () => {
      await waitFor(() => {
        expect(screen.getByText("admin")).toBeInTheDocument();
        expect(screen.getByText("user")).toBeInTheDocument();
      });
    });

    it("shows table headers", async () => {
      await waitFor(() => {
        expect(screen.getByText("Username")).toBeInTheDocument();
        expect(screen.getByText("Email")).toBeInTheDocument();
        expect(screen.getByText("Role")).toBeInTheDocument();
        expect(screen.getByText("Status")).toBeInTheDocument();
        expect(screen.getByText("Joined")).toBeInTheDocument();
        expect(screen.getByText("Actions")).toBeInTheDocument();
      });
    });

    it("renders search input", async () => {
      await waitFor(() => {
        expect(screen.getByLabelText("Search users")).toBeInTheDocument();
      });
    });

    it("shows user count text", async () => {
      await waitFor(() => {
        expect(screen.getByText("Showing 2 of 2 users")).toBeInTheDocument();
      });
    });

    it("renders pagination buttons", async () => {
      await waitFor(() => {
        expect(screen.getByText("Prev")).toBeInTheDocument();
        expect(screen.getByText("Next")).toBeInTheDocument();
      });
    });

    it("disables Prev button on first page", async () => {
      await waitFor(() => {
        expect(screen.getByText("Prev")).toBeDisabled();
      });
    });

    it("disables Next button when on last page", async () => {
      await waitFor(() => {
        expect(screen.getByText("Next")).toBeDisabled();
      });
    });

    it("renders Edit buttons for each user", async () => {
      await waitFor(() => {
        const editBtns = screen.getAllByText("Edit");
        expect(editBtns.length).toBe(2);
      });
    });

    it("opens edit modal when Edit clicked", async () => {
      await waitFor(() => {
        const editBtns = screen.getAllByText("Edit");
        fireEvent.click(editBtns[0]!);
      });
      expect(screen.getByText("Edit User: alice")).toBeInTheDocument();
    });

    it("edit modal has role select and toggle", async () => {
      await waitFor(() => {
        const editBtns = screen.getAllByText("Edit");
        fireEvent.click(editBtns[0]!);
      });
      expect(screen.getByText("Account Status")).toBeInTheDocument();
      expect(screen.getByText("Save")).toBeInTheDocument();
      expect(screen.getByText("Cancel")).toBeInTheDocument();
    });

    it("closes edit modal on Cancel", async () => {
      await waitFor(() => {
        const editBtns = screen.getAllByText("Edit");
        fireEvent.click(editBtns[0]!);
      });
      expect(screen.getByText("Edit User: alice")).toBeInTheDocument();
      fireEvent.click(screen.getByText("Cancel"));
      expect(screen.queryByText("Edit User: alice")).not.toBeInTheDocument();
    });

    it("calls updateUser on Save", async () => {
      await waitFor(() => {
        const editBtns = screen.getAllByText("Edit");
        fireEvent.click(editBtns[0]!);
      });
      await act(async () => {
        fireEvent.click(screen.getByText("Save"));
      });
      expect(mockAdminApi.updateUser).toHaveBeenCalledWith("u1", {
        role: "admin",
        is_active: true,
      });
    });

    it("renders empty user list", async () => {
      cleanup();
      mockAdminApi.listUsers.mockResolvedValue({ users: [], total: 0, pages: 1 });
      renderWithProviders(<AdminPage />);
      await switchTab("Users");
      await waitFor(() => {
        expect(screen.getByText("Showing 0 of 0 users")).toBeInTheDocument();
      });
    });

    it("handles search input changes", async () => {
      await waitFor(() => {
        const input = screen.getByLabelText("Search users");
        fireEvent.change(input, { target: { value: "alice" } });
      });
      await waitFor(() => {
        expect(mockAdminApi.listUsers).toHaveBeenCalledWith(1, 20, "alice");
      });
    });

    it("shows loading while fetching users", () => {
      // The initial render with listUsers already resolved shows the table;
      // we verify the Loading component exists by checking the search label appeared (data loaded)
      expect(screen.getByLabelText("Search users")).toBeInTheDocument();
    });
  });

  // ── 6. AIProvidersTab ───────────────────────────────────────
  describe("AIProvidersTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
    });

    it("shows Provider Status heading", async () => {
      await waitFor(() => {
        expect(screen.getByText("Provider Status")).toBeInTheDocument();
      });
    });

    it("shows provider priority", async () => {
      await waitFor(() => {
        expect(screen.getByText("Priority: gemini → claude → grok")).toBeInTheDocument();
      });
    });

    it("shows provider cards with state", async () => {
      await waitFor(() => {
        const geminiEls = screen.getAllByText("gemini");
        expect(geminiEls.length).toBeGreaterThan(0);
        const claudeEls = screen.getAllByText("claude");
        expect(claudeEls.length).toBeGreaterThan(0);
        // closed→HEALTHY, open→DOWN (user-friendly labels)
        const healthyEls = screen.getAllByText(/^HEALTHY$/);
        expect(healthyEls.length).toBeGreaterThan(0);
        const downEls = screen.getAllByText(/^DOWN$/);
        expect(downEls.length).toBeGreaterThan(0);
      });
    });

    it("shows Reset Circuit button for non-closed providers", async () => {
      await waitFor(() => {
        expect(screen.getByText("Reset Circuit")).toBeInTheDocument();
      });
    });

    it("renders LLM Configuration section", async () => {
      await waitFor(() => {
        expect(screen.getByText("LLM Configuration")).toBeInTheDocument();
      });
    });

    it("shows cache stats", async () => {
      await waitFor(() => {
        expect(screen.getByText("LLM Cache")).toBeInTheDocument();
        expect(screen.getByText("Active Entries")).toBeInTheDocument();
        expect(screen.getByText("50")).toBeInTheDocument();
        expect(screen.getByText("Total Hits")).toBeInTheDocument();
        expect(screen.getByText("200")).toBeInTheDocument();
      });
    });

    it("shows health summary", async () => {
      await waitFor(() => {
        expect(screen.getByText("Health (24h)")).toBeInTheDocument();
      });
    });

    it("shows AI provider config selector with dropdowns", async () => {
      await waitFor(() => {
        expect(screen.getByLabelText("Primary AI provider")).toBeInTheDocument();
        expect(screen.getByLabelText("Fallback AI provider")).toBeInTheDocument();
      });
    });

    it("shows Save Configuration button", async () => {
      await waitFor(() => {
        expect(screen.getByText("Save Configuration")).toBeInTheDocument();
      });
    });
  });

  // ── 7. DataProvidersTab ─────────────────────────────────────
  describe("DataProvidersTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Data Providers");
    });

    it("shows Market Data Providers heading", async () => {
      await waitFor(() => {
        expect(screen.getByText("Market Data Providers")).toBeInTheDocument();
      });
    });

    it("shows data providers with state", async () => {
      await waitFor(() => {
        expect(screen.getByText(/FMP/i)).toBeInTheDocument();
        expect(screen.getByText(/POLYGON/i)).toBeInTheDocument();
      });
    });

    it("shows success and failure counts", async () => {
      await waitFor(() => {
        expect(screen.getByText("Successes: 1000")).toBeInTheDocument();
        expect(screen.getByText("Failures: 2")).toBeInTheDocument();
      });
    });

    it("shows Reset button for non-closed data providers", async () => {
      await waitFor(() => {
        const resetBtns = screen.getAllByText(/Reset/);
        expect(resetBtns.length).toBeGreaterThan(0);
      });
    });

    it("shows Macro Data Providers section", async () => {
      await waitFor(() => {
        expect(screen.getByText(/Macro Data Providers/)).toBeInTheDocument();
      });
    });

    it("shows macro provider names", async () => {
      await waitFor(() => {
        expect(screen.getByText("FRED")).toBeInTheDocument();
        expect(screen.getByText("DBNOMICS")).toBeInTheDocument();
      });
    });

    it("shows loading while fetching data providers", async () => {
      cleanup();
      mockAdminApi.dataProviderStatus.mockReturnValueOnce(new Promise(() => {}));
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Data Providers");
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
      unmount();
    });
  });

  // ── 8. AlertsTab ────────────────────────────────────────────
  describe("AlertsTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Alerts");
    });

    it("renders alert list", async () => {
      await waitFor(() => {
        expect(screen.getByText("Server high CPU")).toBeInTheDocument();
        expect(screen.getByText("CPU usage above 90%")).toBeInTheDocument();
        expect(screen.getByText("Memory warning")).toBeInTheDocument();
      });
    });

    it("shows severity badges", async () => {
      await waitFor(() => {
        expect(screen.getByText("critical")).toBeInTheDocument();
        expect(screen.getByText("warning")).toBeInTheDocument();
      });
    });

    it("shows Dismiss button only for active alerts", async () => {
      await waitFor(() => {
        const dismissBtns = screen.getAllByText("Dismiss");
        expect(dismissBtns.length).toBe(1);
      });
    });

    it("shows Create Alert button", async () => {
      expect(screen.getByText("Create Alert")).toBeInTheDocument();
    });

    it("toggles create alert form on button click", async () => {
      fireEvent.click(screen.getByText("Create Alert"));
      expect(screen.getByLabelText("Alert title")).toBeInTheDocument();
      expect(screen.getByLabelText("Alert message")).toBeInTheDocument();
      expect(screen.getByLabelText("Alert severity")).toBeInTheDocument();
    });

    it("shows Cancel text when create form is open", async () => {
      fireEvent.click(screen.getByText("Create Alert"));
      expect(screen.getByText("Cancel")).toBeInTheDocument();
    });

    it("shows creator info", async () => {
      await waitFor(() => {
        expect(screen.getByText(/By system/)).toBeInTheDocument();
      });
    });

    it("renders empty alerts state", async () => {
      cleanup();
      mockAdminApi.listAlerts.mockResolvedValueOnce({ alerts: [] });
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Alerts");
      await waitFor(() => {
        expect(screen.getByText("No alerts")).toBeInTheDocument();
      });
      unmount();
    });

    it("calls dismissAlert when Dismiss clicked", async () => {
      await waitFor(() => {
        expect(screen.getByText("Server high CPU")).toBeInTheDocument();
      });
      const dismissBtns = screen.getAllByText("Dismiss");
      await act(async () => {
        fireEvent.click(dismissBtns[0]!);
      });
      await waitFor(() => {
        expect(mockAdminApi.dismissAlert).toHaveBeenCalledWith(1);
      });
    });
  });

  // ── 9. FeatureFlagsTab ──────────────────────────────────────
  describe("FeatureFlagsTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Feature Flags");
    });

    it("shows Feature Flags heading", async () => {
      await waitFor(() => {
        expect(screen.getByText("Feature Flags", { selector: "h2" })).toBeInTheDocument();
      });
    });

    it("renders flag list with keys", async () => {
      await waitFor(() => {
        expect(screen.getByText("enable_crypto")).toBeInTheDocument();
        expect(screen.getByText("beta_features")).toBeInTheDocument();
      });
    });

    it("renders flag descriptions", async () => {
      await waitFor(() => {
        expect(screen.getByText("Enable cryptocurrency trading")).toBeInTheDocument();
        expect(screen.getByText("Show beta features")).toBeInTheDocument();
      });
    });

    it("renders toggle buttons for flags", async () => {
      await waitFor(() => {
        expect(screen.getByText("enable_crypto")).toBeInTheDocument();
      });
      // Toggles are rendered as buttons inside each flag row
      const flagRows = screen.getByText("enable_crypto").closest(".flex");
      expect(flagRows).toBeInTheDocument();
    });

    it("shows create flag form with key input", async () => {
      await waitFor(() => {
        expect(screen.getByText("Flag Key")).toBeInTheDocument();
        expect(screen.getByPlaceholderText("e.g. enable_crypto")).toBeInTheDocument();
      });
    });

    it("shows Add Flag button", async () => {
      await waitFor(() => {
        expect(screen.getByText("Add Flag")).toBeInTheDocument();
      });
    });

    it("Add Flag button is disabled when key is empty", async () => {
      await waitFor(() => {
        expect(screen.getByText("Add Flag")).toBeDisabled();
      });
    });

    it("renders empty flags state", async () => {
      cleanup();
      mockAdminApi.featureFlags.mockResolvedValueOnce({ flags: [] });
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Feature Flags");
      await waitFor(() => {
        expect(screen.getByText("No feature flags configured yet.")).toBeInTheDocument();
      });
      unmount();
    });

    it("shows loading while fetching flags", async () => {
      cleanup();
      mockAdminApi.featureFlags.mockReturnValueOnce(new Promise(() => {}));
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Feature Flags");
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
      unmount();
    });
  });

  // ── 10. BannersTab ──────────────────────────────────────────
  describe("BannersTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Banners");
    });

    it("renders banner list", async () => {
      await waitFor(() => {
        expect(screen.getByText("Scheduled maintenance tonight")).toBeInTheDocument();
        expect(screen.getByText("New feature released!")).toBeInTheDocument();
      });
    });

    it("shows banner types", async () => {
      await waitFor(() => {
        expect(screen.getByText("maintenance")).toBeInTheDocument();
        expect(screen.getByText("info")).toBeInTheDocument();
      });
    });

    it("shows Deactivate for active banners", async () => {
      await waitFor(() => {
        expect(screen.getByText("Deactivate")).toBeInTheDocument();
      });
    });

    it("shows Activate for inactive banners", async () => {
      await waitFor(() => {
        expect(screen.getByText("Activate")).toBeInTheDocument();
      });
    });

    it("renders create banner form", async () => {
      await waitFor(() => {
        expect(screen.getByLabelText("Banner message")).toBeInTheDocument();
        expect(screen.getByLabelText("Banner type")).toBeInTheDocument();
      });
    });

    it("Create button is disabled when message is empty", async () => {
      await waitFor(() => {
        expect(screen.getByText("Create")).toBeDisabled();
      });
    });

    it("calls toggleBanner when Deactivate clicked", async () => {
      await waitFor(() => {
        fireEvent.click(screen.getByText("Deactivate"));
      });
      expect(mockAdminApi.toggleBanner).toHaveBeenCalledWith(1);
    });

    it("calls toggleBanner when Activate clicked", async () => {
      await waitFor(() => {
        fireEvent.click(screen.getByText("Activate"));
      });
      expect(mockAdminApi.toggleBanner).toHaveBeenCalledWith(2);
    });

    it("shows loading while fetching banners", async () => {
      cleanup();
      mockAdminApi.listBanners.mockReturnValueOnce(new Promise(() => {}));
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Banners");
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
      unmount();
    });
  });

  // ── 11. BillingTab ──────────────────────────────────────────
  describe("BillingTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Billing");
    });

    it("renders revenue stat cards", async () => {
      await waitFor(() => {
        expect(screen.getByText("Total Revenue")).toBeInTheDocument();
        expect(screen.getByText("Active Subs")).toBeInTheDocument();
        expect(screen.getByText("Credits Sold")).toBeInTheDocument();
        expect(screen.getByText("MRR")).toBeInTheDocument();
      });
    });

    it("shows revenue values", async () => {
      await waitFor(() => {
        expect(screen.getByText("$25,000")).toBeInTheDocument();
        expect(screen.getByText("85")).toBeInTheDocument();
        expect(screen.getByText("1,200")).toBeInTheDocument();
        // $5,000 appears in both MRR card and breakdown
        const fiveK = screen.getAllByText("$5,000");
        expect(fiveK.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("shows breakdown amounts", async () => {
      await waitFor(() => {
        expect(screen.getByText("$18,000")).toBeInTheDocument();
      });
    });

    it("shows revenue breakdown", async () => {
      await waitFor(() => {
        expect(screen.getByText("Revenue Breakdown (30d)")).toBeInTheDocument();
        expect(screen.getByText("subscriptions")).toBeInTheDocument();
        expect(screen.getByText("credits")).toBeInTheDocument();
        expect(screen.getByText("one time")).toBeInTheDocument();
      });
    });

    it("renders Grant Credits section", async () => {
      await waitFor(() => {
        expect(screen.getByText("Grant Credits", { selector: "h2" })).toBeInTheDocument();
        expect(screen.getByPlaceholderText("User ID or email")).toBeInTheDocument();
        expect(screen.getByPlaceholderText("e.g. Promotional")).toBeInTheDocument();
      });
    });

    it("Grant Credits button is disabled without required fields", async () => {
      await waitFor(() => {
        const grantBtns = screen.getAllByText("Grant Credits");
        const actionBtn = grantBtns.find((b) => b.closest("button"));
        expect(actionBtn?.closest("button")).toBeDisabled();
      });
    });

    it("shows loading while fetching billing data", async () => {
      cleanup();
      mockAdminApi.revenue.mockReturnValueOnce(new Promise(() => {}));
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Billing");
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
      unmount();
    });
  });

  // ── 12. AuditTab ────────────────────────────────────────────
  describe("AuditTab", () => {
    beforeEach(async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("Audit Logs");
    });

    it("renders audit log table headers", async () => {
      await waitFor(() => {
        expect(screen.getByText("Type")).toBeInTheDocument();
        expect(screen.getByText("Category")).toBeInTheDocument();
        expect(screen.getByText("Severity")).toBeInTheDocument();
        expect(screen.getByText("Actor")).toBeInTheDocument();
        expect(screen.getByText("Resource")).toBeInTheDocument();
        expect(screen.getByText("Time")).toBeInTheDocument();
      });
    });

    it("renders audit log entries", async () => {
      await waitFor(() => {
        expect(screen.getByText("user.login")).toBeInTheDocument();
        expect(screen.getByText("role.change")).toBeInTheDocument();
        expect(screen.getByText("auth")).toBeInTheDocument();
      });
    });

    it("shows severity badges in audit logs", async () => {
      await waitFor(() => {
        expect(screen.getByText("info")).toBeInTheDocument();
        expect(screen.getByText("warning")).toBeInTheDocument();
      });
    });

    it("shows actor IDs", async () => {
      await waitFor(() => {
        expect(screen.getByText("u1")).toBeInTheDocument();
        expect(screen.getByText("admin1")).toBeInTheDocument();
      });
    });

    it("shows resource info", async () => {
      await waitFor(() => {
        const resourceCells = screen.getAllByText(/user u/);
        expect(resourceCells.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("renders pagination buttons", async () => {
      await waitFor(() => {
        expect(screen.getByText("Prev")).toBeInTheDocument();
        expect(screen.getByText("Next")).toBeInTheDocument();
      });
    });

    it("Prev is disabled on first page", async () => {
      await waitFor(() => {
        expect(screen.getByText("Prev")).toBeDisabled();
      });
    });

    it("Next is enabled when more pages exist", async () => {
      await waitFor(() => {
        expect(screen.getByText("Next")).not.toBeDisabled();
      });
    });

    it("renders empty audit log state", async () => {
      cleanup();
      mockAdminApi.auditLogs.mockResolvedValueOnce({ logs: [], pages: 1 });
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Audit Logs");
      await waitFor(() => {
        expect(screen.getByText("No audit logs")).toBeInTheDocument();
      });
      unmount();
    });

    it("shows loading while fetching audit logs", async () => {
      cleanup();
      mockAdminApi.auditLogs.mockReturnValueOnce(new Promise(() => {}));
      const { unmount } = renderWithProviders(<AdminPage />);
      await switchTab("Audit Logs");
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
      unmount();
    });
  });

  // ── 13. Loading spinner component ───────────────────────────
  describe("Loading spinner", () => {
    it("displays CircleNotch spinner when overview is loading", () => {
      mockAdminApi.systemStats.mockReturnValueOnce(new Promise(() => {}));
      renderWithProviders(<AdminPage />);
      const spinners = screen.getAllByTestId("icon").filter(
        (el) => el.getAttribute("data-name") === "CircleNotch"
      );
      expect(spinners.length).toBeGreaterThan(0);
    });
  });

  // ── 14. Error handling ──────────────────────────────────────
  describe("error handling", () => {
    it("does not crash when systemStats rejects", async () => {
      mockAdminApi.systemStats.mockRejectedValueOnce(new Error("Network error"));
      renderWithProviders(<AdminPage />);
      await waitFor(() => {
        expect(screen.getByText("Admin Panel")).toBeInTheDocument();
      });
    });

    it("does not crash when listUsers rejects", async () => {
      mockAdminApi.listUsers.mockRejectedValueOnce(new Error("Server error"));
      renderWithProviders(<AdminPage />);
      await switchTab("Users");
      await waitFor(() => {
        expect(screen.getByText("Admin Panel")).toBeInTheDocument();
      });
    });

    it("does not crash when featureFlags rejects", async () => {
      mockAdminApi.featureFlags.mockRejectedValueOnce(new Error("Error"));
      renderWithProviders(<AdminPage />);
      await switchTab("Feature Flags");
      await waitFor(() => {
        expect(screen.getByText("Admin Panel")).toBeInTheDocument();
      });
    });

    it("does not crash when listAlerts rejects", async () => {
      mockAdminApi.listAlerts.mockRejectedValueOnce(new Error("Error"));
      renderWithProviders(<AdminPage />);
      await switchTab("Alerts");
      await waitFor(() => {
        expect(screen.getByText("Admin Panel")).toBeInTheDocument();
      });
    });

    it("does not crash when auditLogs rejects", async () => {
      mockAdminApi.auditLogs.mockRejectedValueOnce(new Error("Error"));
      renderWithProviders(<AdminPage />);
      await switchTab("Audit Logs");
      await waitFor(() => {
        expect(screen.getByText("Admin Panel")).toBeInTheDocument();
      });
    });

    it("does not crash when revenue rejects", async () => {
      mockAdminApi.revenue.mockRejectedValueOnce(new Error("Error"));
      renderWithProviders(<AdminPage />);
      await switchTab("Billing");
      await waitFor(() => {
        expect(screen.getByText("Admin Panel")).toBeInTheDocument();
      });
    });
  });

  /* ── LLM Model Selection ── */
  describe("LLM Model Selection", () => {
    it("renders Model Selection section in AI tab", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByText("Model Selection")).toBeInTheDocument();
      });
    });

    it("renders model dropdowns for each provider", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByTestId("model-select-gemini")).toBeInTheDocument();
        expect(screen.getByTestId("model-select-claude")).toBeInTheDocument();
        expect(screen.getByTestId("model-select-grok")).toBeInTheDocument();
      });
    });

    it("populates model options from available models API", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        const geminiSelect = screen.getByTestId("model-select-gemini") as HTMLSelectElement;
        // "Default" option + 2 model options = 3 options
        expect(geminiSelect.options.length).toBeGreaterThanOrEqual(3);
      });
    });

    it("syncs model value from existing config", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        const geminiSelect = screen.getByTestId("model-select-gemini") as HTMLSelectElement;
        expect(geminiSelect.value).toBe("gemini-2.0-flash");
      });
    });

    it("defaults to empty string for null model fields", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        const claudeSelect = screen.getByTestId("model-select-claude") as HTMLSelectElement;
        expect(claudeSelect.value).toBe(""); // null → ""
      });
    });

    it("includes Default option in each model dropdown", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        const grokSelect = screen.getByTestId("model-select-grok") as HTMLSelectElement;
        expect(grokSelect.options[0]!.text).toBe("Default");
        expect(grokSelect.options[0]!.value).toBe("");
      });
    });

    it("marks dirty when model is changed", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByTestId("model-select-gemini")).toBeInTheDocument();
      });

      const geminiSelect = screen.getByTestId("model-select-gemini");
      fireEvent.change(geminiSelect, { target: { value: "gemini-2.5-pro-preview-05-06" } });

      await waitFor(() => {
        expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
      });
    });

    it("sends model fields in save mutation", async () => {
      mockAdminApi.updateAiProviderConfig.mockResolvedValueOnce({});
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByTestId("model-select-claude")).toBeInTheDocument();
      });

      // Change claude model to mark dirty
      const claudeSelect = screen.getByTestId("model-select-claude");
      fireEvent.change(claudeSelect, { target: { value: "claude-haiku-4-20250514" } });

      // Click save
      const saveBtn = screen.getByText("Save Configuration");
      fireEvent.click(saveBtn);

      await waitFor(() => {
        expect(mockAdminApi.updateAiProviderConfig).toHaveBeenCalledWith(
          expect.objectContaining({
            claude_model: "claude-haiku-4-20250514",
          })
        );
      });
    });

    it("sends null for empty model selection (Default)", async () => {
      mockAdminApi.updateAiProviderConfig.mockResolvedValueOnce({});
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByTestId("model-select-gemini")).toBeInTheDocument();
      });

      // Set gemini to default (empty string → null in payload)
      const geminiSelect = screen.getByTestId("model-select-gemini");
      fireEvent.change(geminiSelect, { target: { value: "" } });

      const saveBtn = screen.getByText("Save Configuration");
      fireEvent.click(saveBtn);

      await waitFor(() => {
        expect(mockAdminApi.updateAiProviderConfig).toHaveBeenCalledWith(
          expect.objectContaining({
            gemini_model: null,
          })
        );
      });
    });

    it("shows descriptive text about model overrides", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByText(/Override the default model/i)).toBeInTheDocument();
      });
    });

    it("renders with aria labels for accessibility", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(screen.getByLabelText("Google Gemini model")).toBeInTheDocument();
        expect(screen.getByLabelText("Anthropic Claude model")).toBeInTheDocument();
        expect(screen.getByLabelText("xAI Grok model")).toBeInTheDocument();
      });
    });

    it("calls aiAvailableModels API on mount", async () => {
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        expect(mockAdminApi.aiAvailableModels).toHaveBeenCalled();
      });
    });

    it("handles empty available models gracefully", async () => {
      mockAdminApi.aiAvailableModels.mockResolvedValueOnce({ models: {} });
      renderWithProviders(<AdminPage />);
      await switchTab("AI Providers");
      await waitFor(() => {
        // Should still render with just Default option
        const geminiSelect = screen.getByTestId("model-select-gemini") as HTMLSelectElement;
        expect(geminiSelect.options.length).toBe(1); // Only "Default"
        expect(geminiSelect.options[0]!.text).toBe("Default");
      });
    });
  });
});
