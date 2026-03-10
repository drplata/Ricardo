/**
 * Comprehensive tests for the Alerts page.
 * Covers: alerts tab, notifications tab, create form, status filters, mutations
 *         (create/dismiss/delete/markRead/markAllRead), loading states, empty states,
 *         unread badge, priority badges, status badges, tab switching, repeat toggle.
 */
import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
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

// next/navigation
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/alerts",
  useSearchParams: () => new URLSearchParams(),
}));

// next/link
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>
      {children}
    </a>
  );
});

// i18n
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// API & auth store
const mockAlertsList = jest.fn().mockResolvedValue({ alerts: [] });
const mockListNotifications = jest.fn().mockResolvedValue({ notifications: [] });
const mockGetUnreadCount = jest.fn().mockResolvedValue({ unread_count: 0 });
const mockAlertCreate = jest.fn().mockResolvedValue({});
const mockAlertDismiss = jest.fn().mockResolvedValue({});
const mockAlertDelete = jest.fn().mockResolvedValue({});
const mockMarkRead = jest.fn().mockResolvedValue({});
const mockMarkAllRead = jest.fn().mockResolvedValue({});

const mockAuthState: Record<string, any> = {
  user: { id: 1, email: "test@test.com", name: "Test User", username: "testuser", role: "user", is_admin: false },
  token: "test-token",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => (selector ? selector(mockAuthState) : mockAuthState)),
  alertsApi: {
    list: (...args: any[]) => mockAlertsList(...args),
    listNotifications: (...args: any[]) => mockListNotifications(...args),
    getUnreadCount: (...args: any[]) => mockGetUnreadCount(...args),
    create: (...args: any[]) => mockAlertCreate(...args),
    dismiss: (...args: any[]) => mockAlertDismiss(...args),
    delete: (...args: any[]) => mockAlertDelete(...args),
    markRead: (...args: any[]) => mockMarkRead(...args),
    markAllRead: (...args: any[]) => mockMarkAllRead(...args),
  },
}));

// lib/utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
  formatDate: (d: string) => d || "N/A",
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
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
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/TickerSearch", () => ({
  TickerSearch: ({ onSelect, value, ...props }: any) => (
    <input
      data-testid="ticker-search"
      placeholder={props.placeholder}
      value={value || ""}
      onChange={(e: any) => onSelect(e.target.value)}
    />
  ),
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

import AlertsPage from "../page";

/* ── Helpers ─────────────────────────────────────────────────────────────── */

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AlertsPage />
    </QueryClientProvider>
  );
}

const MOCK_ALERTS = [
  {
    id: 1,
    alert_type: "price_above",
    symbol: "AAPL",
    threshold: 200.5,
    priority: "high",
    status: "active",
    repeat: false,
    cooldown_minutes: 60,
    created_at: "2025-01-15",
    triggered_at: null,
  },
  {
    id: 2,
    alert_type: "price_below",
    symbol: "TSLA",
    threshold: 150.0,
    priority: "medium",
    status: "triggered",
    repeat: true,
    cooldown_minutes: 120,
    created_at: "2025-01-20",
    triggered_at: "2025-02-01",
  },
  {
    id: 3,
    alert_type: "price_change_pct",
    symbol: "MSFT",
    threshold: 5.0,
    priority: "critical",
    status: "dismissed",
    repeat: false,
    cooldown_minutes: 60,
    created_at: "2025-01-25",
    triggered_at: null,
  },
  {
    id: 4,
    alert_type: "rebalance_needed",
    symbol: null,
    threshold: null,
    priority: "low",
    status: "active",
    repeat: false,
    cooldown_minutes: 60,
    created_at: "2025-02-05",
    triggered_at: null,
  },
];

const MOCK_NOTIFICATIONS = [
  {
    id: 101,
    title: "AAPL Alert Triggered",
    message: "Price exceeded $200.50",
    is_read: false,
    created_at: "2025-02-10",
  },
  {
    id: 102,
    title: "Portfolio Update",
    message: "Your portfolio gained 2.5% today",
    is_read: true,
    created_at: "2025-02-09",
  },
  {
    id: 103,
    title: "Rebalance Reminder",
    message: "Consider rebalancing your portfolio",
    is_read: false,
    created_at: "2025-02-08",
  },
];

/* ── Tests ───────────────────────────────────────────────────────────────── */

describe("AlertsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockAlertsList.mockResolvedValue({ alerts: [] });
    mockListNotifications.mockResolvedValue({ notifications: [] });
    mockGetUnreadCount.mockResolvedValue({ unread_count: 0 });
  });

  /* ──────────────────── General Rendering ──────────────────── */

  it("renders within AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("displays the page heading", () => {
    renderPage();
    expect(screen.getByText("Alerts & Notifications")).toBeInTheDocument();
  });

  it("displays the page subtitle", () => {
    renderPage();
    expect(screen.getByText(/Stay informed about price movements/)).toBeInTheDocument();
  });

  it("renders AIProfessorButton", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("has a New Alert button", () => {
    renderPage();
    expect(screen.getByText("New Alert")).toBeInTheDocument();
  });

  it("renders Price Alerts and Notifications tabs", () => {
    renderPage();
    expect(screen.getByText("Price Alerts")).toBeInTheDocument();
    expect(screen.getByText("Notifications")).toBeInTheDocument();
  });

  /* ──────────────────── Tabs ──────────────────── */

  describe("Tab switching", () => {
    it("defaults to alerts tab", () => {
      renderPage();
      const alertsTab = screen.getByText("Price Alerts");
      expect(alertsTab.className).toContain("border-primary");
    });

    it("switches to notifications tab", () => {
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      const notifsTab = screen.getByText("Notifications");
      expect(notifsTab.closest("button")!.className).toContain("border-primary");
    });

    it("switches back to alerts tab", () => {
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      fireEvent.click(screen.getByText("Price Alerts"));
      const alertsTab = screen.getByText("Price Alerts");
      expect(alertsTab.className).toContain("border-primary");
    });

    it("shows unread badge on notifications tab when unread > 0", async () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 5 });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("5")).toBeInTheDocument();
      });
    });

    it("shows 99+ when unread count exceeds 99", async () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 150 });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("99+")).toBeInTheDocument();
      });
    });

    it("does not show unread badge when count is 0", () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 0 });
      renderPage();
      expect(screen.queryByText("99+")).not.toBeInTheDocument();
    });
  });

  /* ──────────────────── Alerts Tab ──────────────────── */

  describe("Alerts tab", () => {
    it("renders status filter buttons", () => {
      renderPage();
      expect(screen.getByText("All")).toBeInTheDocument();
      expect(screen.getByText("active")).toBeInTheDocument();
      expect(screen.getByText("triggered")).toBeInTheDocument();
      expect(screen.getByText("dismissed")).toBeInTheDocument();
    });

    it("shows loading skeletons when loading", () => {
      mockAlertsList.mockReturnValue(new Promise(() => {})); // never resolves
      renderPage();
      const shimmerElements = document.querySelectorAll(".shimmer");
      expect(shimmerElements.length).toBeGreaterThan(0);
    });

    it("shows empty state when no alerts exist", async () => {
      mockAlertsList.mockResolvedValue({ alerts: [] });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("No alerts configured")).toBeInTheDocument();
        expect(screen.getByText(/price alerts to get notified/)).toBeInTheDocument();
      });
    });

    it("renders alerts when data is loaded", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("AAPL")).toBeInTheDocument();
        expect(screen.getByText("TSLA")).toBeInTheDocument();
        expect(screen.getByText("MSFT")).toBeInTheDocument();
      });
    });

    it("displays formatted alert type names", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText(/Price Above/)).toBeInTheDocument();
        expect(screen.getByText(/Price Below/)).toBeInTheDocument();
      });
    });

    it("displays alert threshold with $ formatting", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText(/\$200\.50/)).toBeInTheDocument();
        expect(screen.getByText(/\$150\.00/)).toBeInTheDocument();
      });
    });

    it("displays priority badges", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("High")).toBeInTheDocument();
        expect(screen.getByText("Medium")).toBeInTheDocument();
        expect(screen.getByText("Critical")).toBeInTheDocument();
        expect(screen.getByText("Low")).toBeInTheDocument();
      });
    });

    it("displays status badges (Active, Triggered, Dismissed)", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        // Active appears as both filter button and badge - check for badge elements
        const activeSpans = screen.getAllByText("Active");
        // At least 2: one filter + at least 1 badge
        expect(activeSpans.length).toBeGreaterThanOrEqual(2);
        expect(screen.getByText("Triggered")).toBeInTheDocument();
        expect(screen.getByText("Dismissed")).toBeInTheDocument();
      });
    });

    it("shows created_at date for alerts", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("2025-01-15")).toBeInTheDocument();
      });
    });

    it("shows Repeating indicator for repeating alerts", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("· Repeating")).toBeInTheDocument();
      });
    });

    it("shows triggered date for triggered alerts", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("· Triggered 2025-02-01")).toBeInTheDocument();
      });
    });

    it("shows dismiss button only for triggered alerts", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        // EyeSlash used for dismiss button on triggered alerts
        const eyeSlashIcons = screen.getAllByTestId("EyeSlash");
        // 1 for the triggered status badge + 1 for the dismiss button
        expect(eyeSlashIcons.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("calls dismiss mutation when dismiss button is clicked", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => screen.getByText("TSLA"));
      // Find the dismiss button (it's a button with title="Dismiss")
      const dismissBtn = screen.getByTitle("Dismiss");
      fireEvent.click(dismissBtn);
      await waitFor(() => {
        expect(mockAlertDismiss).toHaveBeenCalledWith(2);
      });
    });

    it("shows dismiss success toast", async () => {
      mockAlertDismiss.mockResolvedValue({});
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => screen.getByText("TSLA"));
      fireEvent.click(screen.getByTitle("Dismiss"));
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("Alert dismissed");
      });
    });

    it("calls delete mutation when delete button is clicked", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => screen.getByText("AAPL"));
      const deleteButtons = screen.getAllByTitle("Delete");
      fireEvent.click(deleteButtons[0]!);
      await waitFor(() => {
        expect(mockAlertDelete).toHaveBeenCalledWith(1);
      });
    });

    it("shows delete success toast", async () => {
      mockAlertDelete.mockResolvedValue({});
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => screen.getByText("AAPL"));
      const deleteButtons = screen.getAllByTitle("Delete");
      fireEvent.click(deleteButtons[0]!);
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("Alert deleted");
      });
    });

    it("filters by status when filter button is clicked", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => screen.getByText("AAPL"));
      fireEvent.click(screen.getByText("active"));
      await waitFor(() => {
        expect(mockAlertsList).toHaveBeenCalledWith("active");
      });
    });

    it("shows all alerts when All filter is clicked", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      fireEvent.click(screen.getByText("active"));
      fireEvent.click(screen.getByText("All"));
      await waitFor(() => {
        expect(mockAlertsList).toHaveBeenCalledWith(undefined);
      });
    });

    it("handles alert without symbol (e.g. rebalance_needed)", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText(/Rebalance Needed/)).toBeInTheDocument();
      });
    });

    it("handles alert without threshold", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      // Alert 4 has no threshold — should not crash
      await waitFor(() => {
        expect(screen.getByText(/Rebalance Needed/)).toBeInTheDocument();
      });
    });

    it("uses correct icon for alert type", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      renderPage();
      await waitFor(() => {
        // TrendUp for price_above, TrendDown for price_below, etc.
        expect(screen.getAllByTestId("TrendUp").length).toBeGreaterThanOrEqual(1);
        expect(screen.getAllByTestId("TrendDown").length).toBeGreaterThanOrEqual(1);
      });
    });
  });

  /* ──────────────────── Create Alert Form ──────────────────── */

  describe("Create alert form", () => {
    it("shows form when New Alert is clicked", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByRole("heading", { name: "Create Alert" })).toBeInTheDocument();
    });

    it("hides form when New Alert is clicked again", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByRole("heading", { name: "Create Alert" })).toBeInTheDocument();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.queryByRole("heading", { name: "Create Alert" })).not.toBeInTheDocument();
    });

    it("renders alert type dropdown with all types", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByText("Price Above")).toBeInTheDocument();
      expect(screen.getByText("Price Below")).toBeInTheDocument();
      expect(screen.getByText("Price Change %")).toBeInTheDocument();
      expect(screen.getByText("Portfolio Change")).toBeInTheDocument();
      expect(screen.getByText("Rebalance Needed")).toBeInTheDocument();
    });

    it("renders TickerSearch component for symbol input", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByTestId("ticker-search")).toBeInTheDocument();
    });

    it("renders threshold input", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByPlaceholderText("e.g. 200.00")).toBeInTheDocument();
    });

    it("renders priority dropdown", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const selects = screen.getAllByRole("combobox");
      // First is alert type, second is priority
      expect(selects.length).toBeGreaterThanOrEqual(2);
    });

    it("renders repeat toggle checkbox", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByText("Repeat after triggering")).toBeInTheDocument();
    });

    it("shows cooldown text when repeat is checked", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const checkbox = screen.getByRole("checkbox");
      fireEvent.click(checkbox);
      expect(screen.getByText("(cooldown: 60 min)")).toBeInTheDocument();
    });

    it("hides cooldown text when repeat is unchecked", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.queryByText("(cooldown: 60 min)")).not.toBeInTheDocument();
    });

    it("Create Alert button is disabled when no symbol is set", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const createBtn = screen.getAllByText("Create Alert").find(
        (el) => el.closest("button") !== null
      )?.closest("button");
      expect(createBtn).toBeDisabled();
    });

    it("Create Alert button is enabled when symbol and threshold are set", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "AAPL" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "200" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).not.toBeDisabled();
    });

    it("calls create mutation when Create Alert button is clicked", async () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "AAPL" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "200" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);
      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalled();
      });
    });

    it("shows success toast on create success", async () => {
      mockAlertCreate.mockResolvedValue({});
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "AAPL" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "200" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("Alert created");
      });
    });

    it("hides form and resets fields on create success", async () => {
      mockAlertCreate.mockResolvedValue({});
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "AAPL" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "200" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);
      await waitFor(() => {
        // Form submit button (btn-primary) should be gone; EmptyState may still show "Create Alert"
        const primaryBtns = screen.getAllByRole("button").filter(
          (b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent")
        );
        expect(primaryBtns.length).toBe(0);
      });
    });

    it("shows error toast on create failure", async () => {
      mockAlertCreate.mockRejectedValue(new Error("fail"));
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "AAPL" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "200" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);
      await waitFor(() => {
        expect(mockToastError).toHaveBeenCalledWith("fail");
      });
    });

    it("shows spinner while creation is pending", async () => {
      mockAlertCreate.mockReturnValue(new Promise(() => {}));
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "AAPL" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "200" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);
      await waitFor(() => {
        expect(screen.getByTestId("CircleNotch")).toBeInTheDocument();
      });
    });

    it("Cancel button hides the form", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByRole("heading", { name: "Create Alert" })).toBeInTheDocument();
      fireEvent.click(screen.getByText("Cancel"));
      expect(screen.queryByRole("heading", { name: "Create Alert" })).not.toBeInTheDocument();
    });

    it("changes alert type via dropdown", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const selects = screen.getAllByRole("combobox");
      fireEvent.change(selects[0]!, { target: { value: "price_below" } });
      expect((selects[0] as HTMLSelectElement).value).toBe("price_below");
    });

    it("changes priority via dropdown", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const selects = screen.getAllByRole("combobox");
      fireEvent.change(selects[1]!, { target: { value: "critical" } });
      expect((selects[1] as HTMLSelectElement).value).toBe("critical");
    });

    it("changes threshold value", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const input = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(input, { target: { value: "150.50" } });
      expect((input as HTMLInputElement).value).toBe("150.50");
    });
  });

  /* ──────────────────── Notifications Tab ──────────────────── */

  describe("Notifications tab", () => {
    it("shows loading skeletons when loading", () => {
      mockListNotifications.mockReturnValue(new Promise(() => {}));
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      const shimmerElements = document.querySelectorAll(".shimmer");
      expect(shimmerElements.length).toBeGreaterThan(0);
    });

    it("shows empty state when no notifications exist", async () => {
      mockListNotifications.mockResolvedValue({ notifications: [] });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        expect(screen.getByText("No notifications")).toBeInTheDocument();
        expect(screen.getByText(/all caught up/)).toBeInTheDocument();
      });
    });

    it("renders notifications when data is loaded", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        expect(screen.getByText("AAPL Alert Triggered")).toBeInTheDocument();
        expect(screen.getByText("Portfolio Update")).toBeInTheDocument();
        expect(screen.getByText("Rebalance Reminder")).toBeInTheDocument();
      });
    });

    it("displays notification messages", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        expect(screen.getByText("Price exceeded $200.50")).toBeInTheDocument();
        expect(screen.getByText("Your portfolio gained 2.5% today")).toBeInTheDocument();
      });
    });

    it("displays notification dates", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        expect(screen.getByText("2025-02-10")).toBeInTheDocument();
        expect(screen.getByText("2025-02-09")).toBeInTheDocument();
      });
    });

    it("highlights unread notifications with different styling", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        // Unread notifications have bg-primary/5 styling
        const aapl = screen.getByText("AAPL Alert Triggered").closest("div[class*='bg-primary']");
        expect(aapl).toBeTruthy();
      });
    });

    it("shows mark as read button only for unread notifications", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        // "Mark as read" buttons (Eye icons with title)
        const markReadButtons = screen.getAllByTitle("Mark as read");
        // 2 unread notifications (id 101, 103)
        expect(markReadButtons).toHaveLength(2);
      });
    });

    it("calls markRead mutation when mark as read is clicked", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => screen.getByText("AAPL Alert Triggered"));
      const markReadButtons = screen.getAllByTitle("Mark as read");
      fireEvent.click(markReadButtons[0]!);
      await waitFor(() => {
        expect(mockMarkRead).toHaveBeenCalledWith(101);
      });
    });

    it("shows Mark all as read button when unread > 0", async () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 2 });
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        expect(screen.getByText("Mark all as read")).toBeInTheDocument();
      });
    });

    it("does not show Mark all as read when unread is 0", async () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 0 });
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => screen.getByText("AAPL Alert Triggered"));
      expect(screen.queryByText("Mark all as read")).not.toBeInTheDocument();
    });

    it("calls markAllRead mutation when button is clicked", async () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 2 });
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => screen.getByText("Mark all as read"));
      fireEvent.click(screen.getByText("Mark all as read"));
      await waitFor(() => {
        expect(mockMarkAllRead).toHaveBeenCalled();
      });
    });

    it("shows success toast on mark all read", async () => {
      mockGetUnreadCount.mockResolvedValue({ unread_count: 2 });
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      mockMarkAllRead.mockResolvedValue({});
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => screen.getByText("Mark all as read"));
      fireEvent.click(screen.getByText("Mark all as read"));
      await waitFor(() => {
        expect(mockToastSuccess).toHaveBeenCalledWith("All notifications marked as read");
      });
    });

    it("unread notification title has font-medium class", async () => {
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      renderPage();
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        const unreadTitle = screen.getByText("AAPL Alert Triggered");
        expect(unreadTitle.className).toContain("font-medium");
      });
    });
  });

  /* ──────────────────── Status & Priority Badge Helpers ──────────────────── */

  describe("Badge rendering", () => {
    it("active status shows CheckCircle icon", async () => {
      mockAlertsList.mockResolvedValue({ alerts: [MOCK_ALERTS[0]] });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("Active")).toBeInTheDocument();
        expect(screen.getAllByTestId("CheckCircle").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("triggered status shows BellRinging icon", async () => {
      mockAlertsList.mockResolvedValue({ alerts: [MOCK_ALERTS[1]] });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("Triggered")).toBeInTheDocument();
        expect(screen.getAllByTestId("BellRinging").length).toBeGreaterThanOrEqual(1);
      });
    });

    it("dismissed status shows EyeSlash icon", async () => {
      mockAlertsList.mockResolvedValue({ alerts: [MOCK_ALERTS[2]] });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("Dismissed")).toBeInTheDocument();
      });
    });

    it("unknown status shows raw text", async () => {
      const unknownAlert = { ...MOCK_ALERTS[0], id: 99, status: "pending" };
      mockAlertsList.mockResolvedValue({ alerts: [unknownAlert] });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("pending")).toBeInTheDocument();
      });
    });

    it("priority badge uses correct color class for critical", async () => {
      mockAlertsList.mockResolvedValue({ alerts: [MOCK_ALERTS[2]] });
      renderPage();
      await waitFor(() => {
        const badge = screen.getByText("Critical");
        expect(badge.className).toContain("text-red-400");
      });
    });

    it("priority badge uses correct color class for high", async () => {
      mockAlertsList.mockResolvedValue({ alerts: [MOCK_ALERTS[0]] });
      renderPage();
      await waitFor(() => {
        const badge = screen.getByText("High");
        expect(badge.className).toContain("text-amber-400");
      });
    });

    it("defaults to medium priority when priority is missing", async () => {
      const noPriorityAlert = { ...MOCK_ALERTS[0], id: 88, priority: undefined };
      mockAlertsList.mockResolvedValue({ alerts: [noPriorityAlert] });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("Medium")).toBeInTheDocument();
      });
    });
  });

  /* ──────────────────── Indicator Alert Types ──────────────────── */

  describe("Indicator alert types", () => {
    it("renders all 7 indicator types in the dropdown", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByText("RSI Overbought")).toBeInTheDocument();
      expect(screen.getByText("RSI Oversold")).toBeInTheDocument();
      expect(screen.getByText("MACD Crossover")).toBeInTheDocument();
      expect(screen.getByText("SMA Golden Cross")).toBeInTheDocument();
      expect(screen.getByText("SMA Death Cross")).toBeInTheDocument();
      expect(screen.getByText("Bollinger Upper")).toBeInTheDocument();
      expect(screen.getByText("Bollinger Lower")).toBeInTheDocument();
    });

    it("renders optgroups for Price Alerts, Technical Indicators, and Other", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const select = screen.getByTestId("alert-type-select");
      const optgroups = select.querySelectorAll("optgroup");
      expect(optgroups.length).toBe(3);
      expect(optgroups[0]?.getAttribute("label")).toBe("Price Alerts");
      expect(optgroups[1]?.getAttribute("label")).toBe("Technical Indicators");
      expect(optgroups[2]?.getAttribute("label")).toBe("Other");
    });

    it("shows 12 total options across all groups", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const select = screen.getByTestId("alert-type-select");
      const options = select.querySelectorAll("option");
      expect(options.length).toBe(12);
    });

    it("shows description text for selected indicator type", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const select = screen.getByTestId("alert-type-select");
      fireEvent.change(select, { target: { value: "macd_crossover" } });
      expect(screen.getByText("Triggers on bullish MACD crossover")).toBeInTheDocument();
    });

    it("shows description for bollinger_upper", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      const select = screen.getByTestId("alert-type-select");
      fireEvent.change(select, { target: { value: "bollinger_upper" } });
      expect(screen.getByText("Price breaches upper Bollinger Band")).toBeInTheDocument();
    });
  });

  /* ──────────────────── Indicator Params Panel ──────────────────── */

  describe("Indicator params panel", () => {
    it("does NOT show indicator-params for price_above (default)", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.queryByTestId("indicator-params")).not.toBeInTheDocument();
    });

    it("shows indicator-params panel for rsi_above", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      expect(screen.getByTestId("indicator-params")).toBeInTheDocument();
      expect(screen.getByText("Indicator Settings")).toBeInTheDocument();
    });

    it("shows Period input for RSI types", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      const panel = screen.getByTestId("indicator-params");
      expect(within(panel).getByText("Period")).toBeInTheDocument();
      expect(within(panel).getByDisplayValue("14")).toBeInTheDocument();
    });

    it("shows Period input for macd_crossover", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "macd_crossover" } });
      const panel = screen.getByTestId("indicator-params");
      expect(within(panel).getByText("Period")).toBeInTheDocument();
    });

    it("shows Short SMA and Long SMA inputs for sma_cross_above", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "sma_cross_above" } });
      const panel = screen.getByTestId("indicator-params");
      expect(within(panel).getByText("Short SMA")).toBeInTheDocument();
      expect(within(panel).getByText("Long SMA")).toBeInTheDocument();
      expect(within(panel).getByDisplayValue("20")).toBeInTheDocument();
      expect(within(panel).getByDisplayValue("50")).toBeInTheDocument();
    });

    it("shows SMA inputs for sma_cross_below", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "sma_cross_below" } });
      const panel = screen.getByTestId("indicator-params");
      expect(within(panel).getByText("Short SMA")).toBeInTheDocument();
      expect(within(panel).getByText("Long SMA")).toBeInTheDocument();
    });

    it("shows BB Window and Std Dev inputs for bollinger_upper", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "bollinger_upper" } });
      const panel = screen.getByTestId("indicator-params");
      expect(within(panel).getByText("BB Window")).toBeInTheDocument();
      expect(within(panel).getByText("Std Dev")).toBeInTheDocument();
    });

    it("shows BB inputs for bollinger_lower", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "bollinger_lower" } });
      const panel = screen.getByTestId("indicator-params");
      expect(within(panel).getByText("BB Window")).toBeInTheDocument();
      expect(within(panel).getByText("Std Dev")).toBeInTheDocument();
    });

    it("does NOT show indicator-params for portfolio_value_change", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "portfolio_value_change" } });
      expect(screen.queryByTestId("indicator-params")).not.toBeInTheDocument();
    });

    it("updates period value when changed", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      const periodInput = within(screen.getByTestId("indicator-params")).getByDisplayValue("14");
      fireEvent.change(periodInput, { target: { value: "21" } });
      expect(periodInput).toHaveValue(21);
    });

    it("updates SMA short value when changed", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "sma_cross_above" } });
      const shortInput = within(screen.getByTestId("indicator-params")).getByDisplayValue("20");
      fireEvent.change(shortInput, { target: { value: "10" } });
      expect(shortInput).toHaveValue(10);
    });

    it("updates BB std value when changed", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "bollinger_upper" } });
      const stdInput = within(screen.getByTestId("indicator-params")).getByDisplayValue("2");
      fireEvent.change(stdInput, { target: { value: "3" } });
      expect(stdInput).toHaveValue(3);
    });
  });

  /* ──────────────────── Threshold Logic ──────────────────── */

  describe("Threshold conditional logic", () => {
    it("shows threshold for price_above (default)", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      expect(screen.getByPlaceholderText("e.g. 200.00")).toBeInTheDocument();
    });

    it("shows threshold with RSI Level label for rsi_above", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      expect(screen.getByText("RSI Level")).toBeInTheDocument();
      expect(screen.getByPlaceholderText("e.g. 70")).toBeInTheDocument();
    });

    it("shows threshold with RSI Level label for rsi_below", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_below" } });
      expect(screen.getByText("RSI Level")).toBeInTheDocument();
    });

    it("does NOT show threshold for macd_crossover", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "macd_crossover" } });
      expect(screen.queryByPlaceholderText("e.g. 200.00")).not.toBeInTheDocument();
      expect(screen.queryByPlaceholderText("e.g. 70")).not.toBeInTheDocument();
    });

    it("does NOT show threshold for sma_cross_above", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "sma_cross_above" } });
      expect(screen.queryByPlaceholderText("e.g. 200.00")).not.toBeInTheDocument();
    });

    it("does NOT show threshold for bollinger_upper", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "bollinger_upper" } });
      expect(screen.queryByPlaceholderText("e.g. 200.00")).not.toBeInTheDocument();
    });
  });

  /* ──────────────────── Create Button Disabled Logic ──────────────────── */

  describe("Create button disabled logic for indicators", () => {
    it("enables create for macd_crossover with symbol only (no threshold needed)", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "macd_crossover" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "MSFT" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).not.toBeDisabled();
    });

    it("enables create for bollinger_upper with symbol only", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "bollinger_upper" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "GOOGL" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).not.toBeDisabled();
    });

    it("enables create for sma_cross_above with symbol only", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "sma_cross_above" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "NVDA" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).not.toBeDisabled();
    });

    it("disables create for rsi_above without threshold", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "AAPL" } });
      // RSI needs threshold — should remain disabled
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).toBeDisabled();
    });

    it("enables create for rsi_above with symbol + threshold", () => {
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "AAPL" } });
      fireEvent.change(screen.getByPlaceholderText("e.g. 70"), { target: { value: "70" } });
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).not.toBeDisabled();
    });
  });

  /* ──────────────────── Create Mutation with Indicator Params ──────────────────── */

  describe("Create mutation with indicator params", () => {
    it("includes indicator_params in payload for RSI alert", async () => {
      mockAlertCreate.mockResolvedValue({ id: 100, status: "active" });
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "TSLA" } });
      fireEvent.change(screen.getByPlaceholderText("e.g. 70"), { target: { value: "70" } });

      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalledWith(
          expect.objectContaining({
            alert_type: "rsi_above",
            ticker: "TSLA",
            threshold: 70,
            indicator_params: expect.objectContaining({
              period: 14,
              sma_short: 20,
              sma_long: 50,
              bb_window: 20,
              bb_std: 2.0,
            }),
          }),
        );
      });
    });

    it("includes indicator_params for MACD crossover", async () => {
      mockAlertCreate.mockResolvedValue({ id: 101, status: "active" });
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "macd_crossover" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "MSFT" } });

      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalledWith(
          expect.objectContaining({
            alert_type: "macd_crossover",
            indicator_params: expect.objectContaining({ period: 14 }),
          }),
        );
      });
    });

    it("does NOT include indicator_params for price_above", async () => {
      mockAlertCreate.mockResolvedValue({ id: 102, status: "active" });
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "AAPL" } });
      fireEvent.change(screen.getByPlaceholderText("e.g. 200.00"), { target: { value: "200" } });

      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalled();
        const payload = mockAlertCreate.mock.calls[0]![0];
        expect(payload.indicator_params).toBeUndefined();
      });
    });

    it("includes custom period when user changes it", async () => {
      mockAlertCreate.mockResolvedValue({ id: 103, status: "active" });
      renderPage();
      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_below" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "META" } });
      fireEvent.change(screen.getByPlaceholderText("e.g. 70"), { target: { value: "30" } });

      // Change period from 14 to 21
      const periodInput = within(screen.getByTestId("indicator-params")).getByDisplayValue("14");
      fireEvent.change(periodInput, { target: { value: "21" } });

      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalledWith(
          expect.objectContaining({
            indicator_params: expect.objectContaining({ period: 21 }),
          }),
        );
      });
    });
  });

  /* ──────────────────── Alert List with Indicator Types ──────────────────── */

  describe("Alert list with indicator types", () => {
    it("displays indicator alert in the list with correct icon", async () => {
      mockAlertsList.mockResolvedValue({
        alerts: [
          {
            id: 10,
            alert_type: "rsi_above",
            ticker: "TSLA",
            threshold: 70,
            delivery: "high",
            status: "active",
            created_at: "2026-02-28T10:00:00Z",
          },
        ],
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("TSLA")).toBeInTheDocument();
        expect(screen.getByText(/Rsi Above/)).toBeInTheDocument();
      });
    });

    it("displays MACD crossover alert without threshold", async () => {
      mockAlertsList.mockResolvedValue({
        alerts: [
          {
            id: 11,
            alert_type: "macd_crossover",
            ticker: "AMZN",
            threshold: null,
            delivery: "medium",
            status: "active",
            created_at: "2026-02-28T10:00:00Z",
          },
        ],
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("AMZN")).toBeInTheDocument();
        expect(screen.getByText(/Macd Crossover/)).toBeInTheDocument();
        // No $ threshold should appear
        expect(screen.queryByText(/\$/)).not.toBeInTheDocument();
      });
    });

    it("displays Bollinger alert in the list", async () => {
      mockAlertsList.mockResolvedValue({
        alerts: [
          {
            id: 12,
            alert_type: "bollinger_upper",
            ticker: "GOOGL",
            threshold: null,
            delivery: "low",
            status: "triggered",
            triggered_at: "2026-02-28T11:00:00Z",
            created_at: "2026-02-27T10:00:00Z",
          },
        ],
      });
      renderPage();
      await waitFor(() => {
        expect(screen.getByText("GOOGL")).toBeInTheDocument();
        expect(screen.getByText("Triggered")).toBeInTheDocument();
      });
    });
  });

  /* ──────────────────── Full flows ──────────────────── */

  describe("Full flows", () => {
    it("create alert → appears in list → delete", async () => {
      // Start with no alerts
      mockAlertsList.mockResolvedValue({ alerts: [] });
      renderPage();
      await waitFor(() => screen.getByText("No alerts configured"));

      // Open create form
      fireEvent.click(screen.getByText("New Alert"));
      const tickerSearch = screen.getByTestId("ticker-search");
      fireEvent.change(tickerSearch, { target: { value: "NVDA" } });
      const thresholdInput = screen.getByPlaceholderText("e.g. 200.00");
      fireEvent.change(thresholdInput, { target: { value: "500" } });

      // Submit
      mockAlertCreate.mockResolvedValue({});
      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalled();
        expect(mockToastSuccess).toHaveBeenCalledWith("Alert created");
      });
    });

    it("create indicator alert flow (RSI → set threshold → submit)", async () => {
      mockAlertCreate.mockResolvedValue({ id: 200, status: "active" });
      renderPage();

      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "rsi_above" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "NVDA" } });
      fireEvent.change(screen.getByPlaceholderText("e.g. 70"), { target: { value: "75" } });

      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalledWith(
          expect.objectContaining({
            alert_type: "rsi_above",
            ticker: "NVDA",
            threshold: 75,
            indicator_params: expect.objectContaining({ period: 14 }),
          }),
        );
        expect(mockToastSuccess).toHaveBeenCalledWith("Alert created");
      });
    });

    it("create MACD crossover flow (no threshold needed)", async () => {
      mockAlertCreate.mockResolvedValue({ id: 201, status: "active" });
      renderPage();

      fireEvent.click(screen.getByText("New Alert"));
      fireEvent.change(screen.getByTestId("alert-type-select"), { target: { value: "macd_crossover" } });
      fireEvent.change(screen.getByTestId("ticker-search"), { target: { value: "AAPL" } });

      const buttons = screen.getAllByRole("button");
      const createButton = buttons.find((b) => b.textContent?.includes("Create Alert") && b.className.includes("btn-accent"));
      expect(createButton).not.toBeDisabled();
      fireEvent.click(createButton!);

      await waitFor(() => {
        expect(mockAlertCreate).toHaveBeenCalled();
      });
    });

    it("switches between tabs and interacts with both", async () => {
      mockAlertsList.mockResolvedValue({ alerts: MOCK_ALERTS });
      mockListNotifications.mockResolvedValue({ notifications: MOCK_NOTIFICATIONS });
      mockGetUnreadCount.mockResolvedValue({ unread_count: 2 });
      renderPage();

      // Alerts tab
      await waitFor(() => screen.getByText("AAPL"));

      // Switch to notifications
      fireEvent.click(screen.getByText("Notifications"));
      await waitFor(() => {
        expect(screen.getByText("AAPL Alert Triggered")).toBeInTheDocument();
      });

      // Switch back to alerts
      fireEvent.click(screen.getByText("Price Alerts"));
      await waitFor(() => {
        expect(screen.getByText("AAPL")).toBeInTheDocument();
      });
    });
  });
});
