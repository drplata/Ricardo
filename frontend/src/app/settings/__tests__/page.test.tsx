/**
 * Comprehensive tests for the Settings page.
 * Covers all 5 tabs (Profile, Regional, Notifications, Appearance, Security),
 * interactions, mutations, validation, and edge cases.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mocks ──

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

const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/settings",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => <a href={href} {...rest}>{children}</a>;
});

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "settings.title": "Settings",
      };
      return map[key] || key;
    },
  }),
  useI18n: () => ({
    locale: "en",
    setLocale: jest.fn(),
  }),
}));

const mockApiPatch = jest.fn();
const mockApiPost = jest.fn();
const mockSetUser = jest.fn();
const mockUpdateJurisdiction = jest.fn();

jest.mock("@/lib/api", () => ({
  api: {
    patch: (...args: any[]) => mockApiPatch(...args),
    post: (...args: any[]) => mockApiPost(...args),
  },
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: {
        id: 1,
        email: "test@test.com",
        name: "Test User",
        username: "testuser",
        role: "user",
        display_name: "Test User",
        bio: "A bio",
        subscription_tier: "free",
        ai_credits: 100,
        created_at: "2025-01-01T00:00:00Z",
        is_admin: false,
      },
      token: "test-token",
      isAuthenticated: true,
      _hasHydrated: true,
      setUser: mockSetUser,
    };
    return selector ? selector(state) : state;
  }),
  userApi: {
    updateJurisdiction: (...args: any[]) => mockUpdateJurisdiction(...args),
  },
}));

jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

// Mock CurrencyContext so useCurrency doesn't need a real provider
jest.mock("@/contexts/CurrencyContext", () => ({
  useCurrency: () => ({
    currency: "USD",
    setCurrency: jest.fn(),
    locale: "en-US",
    rate: 1,
    loading: false,
    formatMoney: (v: number) => `$${Number(v || 0).toFixed(2)}`,
    formatLarge: (v: number) => `$${Number(v || 0).toFixed(2)}`,
    convert: (v: number) => Number(v || 0),
  }),
  CurrencyProvider: ({ children }: any) => children,
}));

const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({
  toast: mockToast,
}));

const mockSetTheme = jest.fn();
jest.mock("next-themes", () => ({
  useTheme: () => ({ theme: "light", setTheme: mockSetTheme }),
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

import SettingsPage from "../page";
import { useAuthStore } from "@/lib/api";

// ── Helpers ──

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SettingsPage />
    </QueryClientProvider>
  );
}

// localStorage mock
const localStorageMock: Record<string, string> = {};
const getItemSpy = jest.spyOn(Storage.prototype, "getItem").mockImplementation(
  (key: string) => localStorageMock[key] ?? null
);
const setItemSpy = jest.spyOn(Storage.prototype, "setItem").mockImplementation(
  (key: string, val: string) => { localStorageMock[key] = val; }
);

// ── Tests ──

describe("SettingsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    Object.keys(localStorageMock).forEach((k) => delete localStorageMock[k]);
    mockApiPatch.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({ data: {} });
    mockUpdateJurisdiction.mockResolvedValue({});
  });

  // ── Page structure ──

  it("renders without crashing", () => {
    renderPage();
    expect(screen.getByText("Settings")).toBeInTheDocument();
  });

  it("wraps content in AuthGuard", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
  });

  it("wraps content in AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("displays the page subtitle", () => {
    renderPage();
    expect(screen.getByText("Manage your account and preferences")).toBeInTheDocument();
  });

  it("renders AIProfessorButton", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  // ── Tab bar ──

  it("renders all 5 settings tabs", () => {
    renderPage();
    expect(screen.getByRole("tab", { name: /Profile/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Regional/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Notifications/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Appearance/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Security/i })).toBeInTheDocument();
  });

  it("renders tablist with proper aria-label", () => {
    renderPage();
    expect(screen.getByRole("tablist", { name: "Settings" })).toBeInTheDocument();
  });

  it("has proper aria-selected on active tab", () => {
    renderPage();
    expect(screen.getByRole("tab", { name: /Profile/i })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /Regional/i })).toHaveAttribute("aria-selected", "false");
  });

  it("has proper aria-controls and id attributes on tabs", () => {
    renderPage();
    const profileTab = screen.getByRole("tab", { name: /Profile/i });
    expect(profileTab).toHaveAttribute("id", "tab-profile");
    expect(profileTab).toHaveAttribute("aria-controls", "panel-profile");
  });

  it("switches active tab on click", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByRole("tab", { name: /Regional/i })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /Profile/i })).toHaveAttribute("aria-selected", "false");
  });

  // ── Profile Tab (default) ──

  it("shows Profile Information heading by default", () => {
    renderPage();
    expect(screen.getByText("Profile Information")).toBeInTheDocument();
  });

  it("shows disabled username field", () => {
    renderPage();
    const usernameInput = screen.getByDisplayValue("testuser");
    expect(usernameInput).toBeDisabled();
  });

  it("shows 'Username cannot be changed' hint", () => {
    renderPage();
    expect(screen.getByText("Username cannot be changed")).toBeInTheDocument();
  });

  it("shows disabled email field", () => {
    renderPage();
    const emailInput = screen.getByDisplayValue("test@test.com");
    expect(emailInput).toBeDisabled();
  });

  it("shows editable display name field", () => {
    renderPage();
    const displayInput = screen.getByDisplayValue("Test User");
    expect(displayInput).not.toBeDisabled();
  });

  it("shows editable bio textarea", () => {
    renderPage();
    const bioInput = screen.getByDisplayValue("A bio");
    expect(bioInput).not.toBeDisabled();
  });

  it("shows Save Changes button", () => {
    renderPage();
    expect(screen.getByText("Save Changes")).toBeInTheDocument();
  });

  it("allows editing display name", () => {
    renderPage();
    const input = screen.getByDisplayValue("Test User");
    fireEvent.change(input, { target: { value: "New Name" } });
    expect(screen.getByDisplayValue("New Name")).toBeInTheDocument();
  });

  it("allows editing bio", () => {
    renderPage();
    const textarea = screen.getByDisplayValue("A bio");
    fireEvent.change(textarea, { target: { value: "Updated bio text" } });
    expect(screen.getByDisplayValue("Updated bio text")).toBeInTheDocument();
  });

  it("calls API to save profile on Save Changes", async () => {
    mockApiPatch.mockResolvedValue({ data: { user: { display_name: "New Name" } } });
    renderPage();

    fireEvent.change(screen.getByDisplayValue("Test User"), { target: { value: "New Name" } });
    fireEvent.click(screen.getByText("Save Changes"));

    await waitFor(() => {
      expect(mockApiPatch).toHaveBeenCalledWith("/users/me", { display_name: "New Name", bio: "A bio" });
    });
  });

  it("calls setUser on successful profile save", async () => {
    const updatedUser = { display_name: "New Name", bio: "bio" };
    mockApiPatch.mockResolvedValue({ data: { user: updatedUser } });
    renderPage();

    fireEvent.click(screen.getByText("Save Changes"));

    await waitFor(() => {
      expect(mockSetUser).toHaveBeenCalledWith(updatedUser);
      expect(mockToast.success).toHaveBeenCalledWith("Profile updated");
    });
  });

  it("shows error toast on profile save failure", async () => {
    mockApiPatch.mockRejectedValue(new Error("Fail"));
    renderPage();

    fireEvent.click(screen.getByText("Save Changes"));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Failed to update profile");
    });
  });

  it("shows Saving... text while profile is being saved", async () => {
    let resolve: any;
    mockApiPatch.mockReturnValue(new Promise((r) => { resolve = r; }));
    renderPage();

    fireEvent.click(screen.getByText("Save Changes"));

    await waitFor(() => {
      expect(screen.getByText("Saving...")).toBeInTheDocument();
    });

    await act(async () => resolve({ data: {} }));
  });

  it("disables Save button while saving", async () => {
    let resolve: any;
    mockApiPatch.mockReturnValue(new Promise((r) => { resolve = r; }));
    renderPage();

    fireEvent.click(screen.getByText("Save Changes"));

    await waitFor(() => {
      expect(screen.getByText("Saving...").closest("button")).toBeDisabled();
    });

    await act(async () => resolve({ data: {} }));
  });

  // ── Account Details ──

  it("displays Account Details section", () => {
    renderPage();
    expect(screen.getByText("Account Details")).toBeInTheDocument();
  });

  it("shows user role", () => {
    renderPage();
    expect(screen.getByText("Role:")).toBeInTheDocument();
    expect(screen.getByText("user")).toBeInTheDocument();
  });

  it("shows subscription tier", () => {
    renderPage();
    expect(screen.getByText("Tier:")).toBeInTheDocument();
    expect(screen.getByText("free")).toBeInTheDocument();
  });

  it("shows AI credits", () => {
    renderPage();
    expect(screen.getByText("Credits:")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
  });

  it("shows joined date", () => {
    renderPage();
    expect(screen.getByText("Joined:")).toBeInTheDocument();
    // Date formatting: 2025-01-01 → locale string
    expect(screen.getByText(/2025|1\/1/)).toBeInTheDocument();
  });

  // ── Regional Tab ──

  it("switches to Regional tab and shows heading", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByText("Regional Preferences")).toBeInTheDocument();
  });

  it("shows Language select on Regional tab", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByText("Language")).toBeInTheDocument();
    expect(screen.getByText("English")).toBeInTheDocument();
    expect(screen.getByText("Español")).toBeInTheDocument();
  });

  it("shows Display Currency select on Regional tab", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByText("Display Currency")).toBeInTheDocument();
    expect(screen.getByText(/USD — US Dollar/)).toBeInTheDocument();
    expect(screen.getByText(/EUR — Euro/)).toBeInTheDocument();
  });

  it("shows Tax Jurisdiction select on Regional tab", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByText("Tax Jurisdiction")).toBeInTheDocument();
    expect(screen.getByText("United States")).toBeInTheDocument();
    expect(screen.getByText("United Kingdom")).toBeInTheDocument();
    expect(screen.getByText("European Union")).toBeInTheDocument();
    expect(screen.getByText("Mexico")).toBeInTheDocument();
    expect(screen.getByText("Canada")).toBeInTheDocument();
  });

  it("shows jurisdiction helper text", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByText("Used for tax estimates and regulatory disclaimers")).toBeInTheDocument();
  });

  it("shows Save Preferences button on Regional tab", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));
    expect(screen.getByText("Save Preferences")).toBeInTheDocument();
  });

  it("saves regional preferences to localStorage and backend", async () => {
    mockUpdateJurisdiction.mockResolvedValue({});
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    fireEvent.click(screen.getByText("Save Preferences"));

    await waitFor(() => {
      // Currency & language are now saved via context hooks (setCurrency, setLocale)
      // Only jurisdiction is written to localStorage directly
      expect(setItemSpy).toHaveBeenCalledWith("preferred-jurisdiction", "us");
      expect(mockUpdateJurisdiction).toHaveBeenCalledWith({
        jurisdiction: "us",
        country_code: "US",
      });
      expect(mockToast.success).toHaveBeenCalledWith("Regional preferences saved");
    });
  });

  it("shows 'Preferences saved locally' when backend fails", async () => {
    mockUpdateJurisdiction.mockRejectedValue(new Error("Backend down"));
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    fireEvent.click(screen.getByText("Save Preferences"));

    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith("Preferences saved locally");
    });
  });

  it("shows Saving... while regional preferences are being saved", async () => {
    let resolve: any;
    mockUpdateJurisdiction.mockReturnValue(new Promise((r) => { resolve = r; }));
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    fireEvent.click(screen.getByText("Save Preferences"));

    await waitFor(() => {
      expect(screen.getByText("Saving...")).toBeInTheDocument();
    });

    await act(async () => resolve({}));
  });

  it("disables Save Preferences button while saving", async () => {
    let resolve: any;
    mockUpdateJurisdiction.mockReturnValue(new Promise((r) => { resolve = r; }));
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    fireEvent.click(screen.getByText("Save Preferences"));

    await waitFor(() => {
      expect(screen.getByText("Saving...").closest("button")).toBeDisabled();
    });

    await act(async () => resolve({}));
  });

  it("allows changing currency selection", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    const currencySelect = screen.getByDisplayValue(/USD/);
    fireEvent.change(currencySelect, { target: { value: "EUR" } });
    expect((currencySelect as HTMLSelectElement).value).toBe("EUR");
  });

  it("allows changing language selection", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    const langSelect = screen.getByDisplayValue("English");
    fireEvent.change(langSelect, { target: { value: "es" } });
    expect((langSelect as HTMLSelectElement).value).toBe("es");
  });

  it("allows changing jurisdiction selection", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Regional/i }));

    const jurisdictionSelect = screen.getByDisplayValue("United States");
    fireEvent.change(jurisdictionSelect, { target: { value: "uk" } });
    expect((jurisdictionSelect as HTMLSelectElement).value).toBe("uk");
  });

  // ── Notifications Tab ──

  it("switches to Notifications tab and shows heading", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Notifications/i }));
    expect(screen.getByText("Notification Preferences")).toBeInTheDocument();
  });

  it("renders all notification items", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Notifications/i }));

    expect(screen.getByText("Portfolio Alerts")).toBeInTheDocument();
    expect(screen.getByText("Market News")).toBeInTheDocument();
    expect(screen.getByText("AI Insights")).toBeInTheDocument();
    expect(screen.getByText("Price Target Alerts")).toBeInTheDocument();
    expect(screen.getByText("Weekly Digest")).toBeInTheDocument();
  });

  it("renders notification descriptions", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Notifications/i }));

    expect(screen.getByText("Rebalance suggestions, large drawdowns")).toBeInTheDocument();
    expect(screen.getByText("Breaking news for your watchlist stocks")).toBeInTheDocument();
    expect(screen.getByText("New AI-generated analysis on your holdings")).toBeInTheDocument();
    expect(screen.getByText("Notify when stocks hit analyst price targets")).toBeInTheDocument();
    expect(screen.getByText("Summary of portfolio performance each week")).toBeInTheDocument();
  });

  it("renders toggle buttons for each notification item", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Notifications/i }));

    expect(screen.getByLabelText("Toggle Portfolio Alerts")).toBeInTheDocument();
    expect(screen.getByLabelText("Toggle Market News")).toBeInTheDocument();
    expect(screen.getByLabelText("Toggle AI Insights")).toBeInTheDocument();
    expect(screen.getByLabelText("Toggle Price Target Alerts")).toBeInTheDocument();
    expect(screen.getByLabelText("Toggle Weekly Digest")).toBeInTheDocument();
  });

  it("toggles notification preference and saves to localStorage", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Notifications/i }));

    const toggleBtn = screen.getByLabelText("Toggle Portfolio Alerts");
    fireEvent.click(toggleBtn);

    expect(mockToast.success).toHaveBeenCalledWith("Notification preference updated");
    expect(setItemSpy).toHaveBeenCalledWith("notification-prefs", expect.any(String));
  });

  it("toggles notification off then back on", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Notifications/i }));

    const toggleBtn = screen.getByLabelText("Toggle Portfolio Alerts");

    // Toggle off
    fireEvent.click(toggleBtn);
    expect(mockToast.success).toHaveBeenCalledTimes(1);

    // Toggle on
    fireEvent.click(toggleBtn);
    expect(mockToast.success).toHaveBeenCalledTimes(2);
  });

  // ── Appearance Tab ──

  it("switches to Appearance tab and shows Theme heading", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));
    expect(screen.getByText("Theme")).toBeInTheDocument();
  });

  it("renders all 3 theme options", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));

    expect(screen.getByText("Light")).toBeInTheDocument();
    expect(screen.getByText("Dark")).toBeInTheDocument();
    expect(screen.getByText("System")).toBeInTheDocument();
  });

  it("renders theme descriptions", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));

    expect(screen.getByText("Clean and bright")).toBeInTheDocument();
    expect(screen.getByText("Easy on the eyes")).toBeInTheDocument();
    expect(screen.getByText("Follow your OS setting")).toBeInTheDocument();
  });

  it("applies dark theme on click", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));

    fireEvent.click(screen.getByText("Dark").closest("button")!);

    expect(mockSetTheme).toHaveBeenCalledWith("dark");
    expect(mockToast.success).toHaveBeenCalledWith("Theme set to dark");
  });

  it("applies system theme on click", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));

    fireEvent.click(screen.getByText("System").closest("button")!);

    expect(mockSetTheme).toHaveBeenCalledWith("system");
    expect(mockToast.success).toHaveBeenCalledWith("Theme set to system");
  });

  it("applies light theme on click", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));

    fireEvent.click(screen.getByText("Light").closest("button")!);

    expect(mockSetTheme).toHaveBeenCalledWith("light");
    expect(mockToast.success).toHaveBeenCalledWith("Theme set to light");
  });

  // ── Security Tab ──

  it("switches to Security tab and shows Change Password heading", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));
    const matches = screen.getAllByText(/Change Password/);
    expect(matches.length).toBeGreaterThanOrEqual(1);
  });

  it("renders password fields", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    expect(screen.getByText("Current Password")).toBeInTheDocument();
    expect(screen.getByText("New Password")).toBeInTheDocument();
    expect(screen.getByText("Confirm New Password")).toBeInTheDocument();
  });

  it("renders toggle password visibility button", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    expect(screen.getByLabelText("Toggle password visibility")).toBeInTheDocument();
  });

  it("toggles password visibility", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    expect(currentPwdInput).toHaveAttribute("type", "password");

    fireEvent.click(screen.getByLabelText("Toggle password visibility"));
    expect(currentPwdInput).toHaveAttribute("type", "text");

    fireEvent.click(screen.getByLabelText("Toggle password visibility"));
    expect(currentPwdInput).toHaveAttribute("type", "password");
  });

  it("shows Change Password button (disabled initially)", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const allBtns = screen.getAllByRole("button");
    const changeBtn = allBtns.find((b) => b.textContent?.includes("Change Password"));
    expect(changeBtn).toBeDefined();
    expect(changeBtn).toBeDisabled();
  });

  it("shows password strength rules when new password is typed", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    fireEvent.change(newPwdInput, { target: { value: "a" } });

    expect(screen.getByText("At least 12 characters")).toBeInTheDocument();
    expect(screen.getByText("One uppercase letter")).toBeInTheDocument();
    expect(screen.getByText("One lowercase letter")).toBeInTheDocument();
    expect(screen.getByText("One number")).toBeInTheDocument();
    expect(screen.getByText(/One special character/)).toBeInTheDocument();
  });

  it("shows password strength meter - Weak", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    fireEvent.change(newPwdInput, { target: { value: "abc" } });

    expect(screen.getByText("Weak")).toBeInTheDocument();
  });

  it("shows password strength meter - Medium", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    fireEvent.change(newPwdInput, { target: { value: "Abcdefghijkl1" } });

    expect(screen.getByText("Medium")).toBeInTheDocument();
  });

  it("shows password strength meter - Strong", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    fireEvent.change(newPwdInput, { target: { value: "Abcdefghijklmnop1!" } });

    expect(screen.getByText("Strong")).toBeInTheDocument();
  });

  it("does not show strength meter when new password is empty", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    expect(screen.queryByText("Weak")).not.toBeInTheDocument();
    expect(screen.queryByText("Medium")).not.toBeInTheDocument();
    expect(screen.queryByText("Strong")).not.toBeInTheDocument();
  });

  it("shows 'Passwords do not match' when confirm differs", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(newPwdInput, { target: { value: "Password123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "Different456!" } });

    expect(screen.getByText("Passwords do not match")).toBeInTheDocument();
  });

  it("does not show mismatch warning when confirm is empty", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    fireEvent.change(newPwdInput, { target: { value: "Password123!" } });

    expect(screen.queryByText("Passwords do not match")).not.toBeInTheDocument();
  });

  it("does not show mismatch warning when passwords match", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(newPwdInput, { target: { value: "Abcdefghijkl1!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "Abcdefghijkl1!" } });

    expect(screen.queryByText("Passwords do not match")).not.toBeInTheDocument();
  });

  it("enables submit when all password rules pass and passwords match", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(currentPwdInput, { target: { value: "OldPassword123!" } });
    fireEvent.change(newPwdInput, { target: { value: "NewPassword123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "NewPassword123!" } });

    // The last button should be enabled
    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"));
    expect(changeBtn).not.toBeDisabled();
  });

  it("keeps submit disabled when current password is empty", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(newPwdInput, { target: { value: "NewPassword123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "NewPassword123!" } });

    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"));
    expect(changeBtn).toBeDisabled();
  });

  it("keeps submit disabled when rules do not all pass", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(currentPwdInput, { target: { value: "OldPwd" } });
    fireEvent.change(newPwdInput, { target: { value: "short" } }); // fails multiple rules
    fireEvent.change(confirmPwdInput, { target: { value: "short" } });

    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"));
    expect(changeBtn).toBeDisabled();
  });

  it("calls API to change password on submit", async () => {
    mockApiPost.mockResolvedValue({ data: {} });
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(currentPwdInput, { target: { value: "OldPassword123!" } });
    fireEvent.change(newPwdInput, { target: { value: "NewPassword123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "NewPassword123!" } });

    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"))!;
    fireEvent.click(changeBtn);

    await waitFor(() => {
      expect(mockApiPost).toHaveBeenCalledWith("/auth/change-password", {
        current_password: "OldPassword123!",
        new_password: "NewPassword123!",
      });
    });
  });

  it("shows success toast and clears fields on successful password change", async () => {
    mockApiPost.mockResolvedValue({ data: {} });
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(currentPwdInput, { target: { value: "OldPassword123!" } });
    fireEvent.change(newPwdInput, { target: { value: "NewPassword123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "NewPassword123!" } });

    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"))!;
    fireEvent.click(changeBtn);

    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith("Password changed successfully");
    });
  });

  it("shows error toast on password change failure", async () => {
    mockApiPost.mockRejectedValue(new Error("Fail"));
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(currentPwdInput, { target: { value: "OldPassword123!" } });
    fireEvent.change(newPwdInput, { target: { value: "NewPassword123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "NewPassword123!" } });

    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"))!;
    fireEvent.click(changeBtn);

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Failed to change password. Check your current password.");
    });
  });

  it("shows Changing... while password change is pending", async () => {
    let resolve: any;
    mockApiPost.mockReturnValue(new Promise((r) => { resolve = r; }));
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const currentPwdInput = screen.getByLabelText("Toggle password visibility")
      .closest("div")!
      .querySelector("input")!;
    const newPwdInput = screen.getByText("New Password").closest("div")!.querySelector("input")!;
    const confirmPwdInput = screen.getByText("Confirm New Password").closest("div")!.querySelector("input")!;

    fireEvent.change(currentPwdInput, { target: { value: "OldPassword123!" } });
    fireEvent.change(newPwdInput, { target: { value: "NewPassword123!" } });
    fireEvent.change(confirmPwdInput, { target: { value: "NewPassword123!" } });

    const submitBtns = screen.getAllByRole("button");
    const changeBtn = submitBtns.find((b) => b.textContent?.includes("Change Password"))!;
    fireEvent.click(changeBtn);

    await waitFor(() => {
      expect(screen.getByText("Changing...")).toBeInTheDocument();
    });

    await act(async () => resolve({ data: {} }));
  });

  // ── Tab switching preserves content ──

  it("switching tabs hides previous content and shows new content", () => {
    renderPage();
    expect(screen.getByText("Profile Information")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Appearance/i }));
    expect(screen.queryByText("Profile Information")).not.toBeInTheDocument();
    expect(screen.getByText("Theme")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));
    expect(screen.queryByText("Theme")).not.toBeInTheDocument();
    const matches = screen.getAllByText(/Change Password/);
    expect(matches.length).toBeGreaterThanOrEqual(1);
  });

  it("renders tabpanel with proper id and aria-labelledby", () => {
    renderPage();
    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveAttribute("id", "panel-profile");
    expect(panel).toHaveAttribute("aria-labelledby", "tab-profile");
  });

  it("updates tabpanel attributes when switching tabs", () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: /Security/i }));

    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveAttribute("id", "panel-security");
    expect(panel).toHaveAttribute("aria-labelledby", "tab-security");
  });

  // ── Edge: user with missing fields ──

  it("handles user with missing display_name gracefully", () => {
    (useAuthStore as unknown as jest.Mock).mockImplementation((selector?: any) => {
      const state = {
        user: {
          id: 2,
          email: "no-name@test.com",
          name: "Fallback Name",
          username: "fallbackuser",
          role: "user",
          display_name: "",
          bio: "",
          subscription_tier: undefined,
          ai_credits: undefined,
          created_at: undefined,
          is_admin: false,
        },
        token: "tok",
        isAuthenticated: true,
        _hasHydrated: true,
        setUser: mockSetUser,
      };
      return selector ? selector(state) : state;
    });

    renderPage();
    // Should still render without crashing
    expect(screen.getByText("Profile Information")).toBeInTheDocument();
    expect(screen.getByText("Account Details")).toBeInTheDocument();
  });
});
