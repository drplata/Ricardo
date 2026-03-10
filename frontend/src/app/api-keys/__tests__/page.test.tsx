/**
 * Comprehensive tests for the API Keys page.
 *
 * Covers: loading state, empty state, keys list rendering (active/revoked),
 * create form toggle, form inputs, create mutation (success + error),
 * new key display + copy, rotate mutation, revoke confirm flow,
 * delete confirm flow, show-revoked toggle, Quick Start guide.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";

// ── Mocks ──────────────────────────────────────────────────────────────

jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return ({ children, ...rest }: any) => (
          <span data-testid={String(prop)} {...rest}>{children}</span>
        );
      },
    }
  );
});

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/api-keys",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

const mockApiKeysApi = {
  list: jest.fn().mockResolvedValue([]),
  create: jest.fn().mockResolvedValue({
    key_id: "k1",
    api_key: "si_secret_abc123",
    name: "My Key",
    scopes: ["read"],
    expires_at: null,
  }),
  rotate: jest.fn().mockResolvedValue({
    key_id: "k1",
    api_key: "si_rotated_xyz",
    name: "My Key",
    scopes: ["read"],
    expires_at: null,
  }),
  revoke: jest.fn().mockResolvedValue({}),
  delete: jest.fn().mockResolvedValue({}),
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "t@t.com", name: "Test", username: "test", role: "user", is_admin: false },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
  apiKeysApi: mockApiKeysApi,
}));

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
  formatDate: (d: string) => d || "n/a",
}));

jest.mock("sonner", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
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

import ApiKeysPage from "../page";

// ── Helpers ────────────────────────────────────────────────────────────

function makeQC() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = makeQC();
  return render(
    <QueryClientProvider client={qc}>
      <ApiKeysPage />
    </QueryClientProvider>
  );
}

const ACTIVE_KEY = {
  key_id: "k1",
  name: "Trading Bot",
  key_prefix: "si_abc",
  scopes: ["portfolio:read", "market:read"],
  created_at: "2026-01-10",
  expires_at: "2026-04-10",
  last_used_at: "2026-02-01",
  is_active: true,
  usage_count: 42,
};

const REVOKED_KEY = {
  key_id: "k2",
  name: "Old Key",
  key_prefix: "si_xyz",
  scopes: ["read"],
  created_at: "2025-06-01",
  is_active: false,
  usage_count: 0,
};

// ── Tests ──────────────────────────────────────────────────────────────

describe("ApiKeysPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockApiKeysApi.list.mockResolvedValue([]);
    Object.assign(navigator, {
      clipboard: { writeText: jest.fn().mockResolvedValue(undefined) },
    });
  });

  // ── Rendering ─────────────────────────────────────────────────────

  it("renders inside AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the page heading and subtitle", () => {
    renderPage();
    expect(screen.getByText("API Keys")).toBeInTheDocument();
    expect(screen.getByText("Manage programmatic access to your account")).toBeInTheDocument();
  });

  it("renders AIProfessorButton", () => {
    renderPage();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("renders New Key button", () => {
    renderPage();
    expect(screen.getByText("New Key")).toBeInTheDocument();
  });

  it("renders Your API Keys section heading", () => {
    renderPage();
    expect(screen.getByText("Your API Keys")).toBeInTheDocument();
  });

  it("renders Quick Start section with X-API-Key header", () => {
    renderPage();
    expect(screen.getByText("Quick Start")).toBeInTheDocument();
    expect(screen.getByText("X-API-Key")).toBeInTheDocument();
  });

  it("renders the show-revoked checkbox", () => {
    renderPage();
    expect(screen.getByText("Show revoked")).toBeInTheDocument();
    expect(screen.getByRole("checkbox")).toBeInTheDocument();
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading skeleton while keys are fetching", () => {
    mockApiKeysApi.list.mockReturnValue(new Promise(() => {})); // never resolves
    const { container } = renderPage();
    const pulses = container.querySelectorAll(".animate-pulse");
    expect(pulses.length).toBeGreaterThanOrEqual(3);
  });

  // ── Empty state ───────────────────────────────────────────────────

  it("shows empty state when no keys exist", async () => {
    mockApiKeysApi.list.mockResolvedValue([]);
    renderPage();
    await waitFor(() => expect(screen.getByText("No API keys yet")).toBeInTheDocument());
    expect(screen.getByText("Create a key to access the API programmatically")).toBeInTheDocument();
  });

  // ── Keys list ─────────────────────────────────────────────────────

  it("renders active key with name, prefix, dates, usage count and scopes", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Trading Bot")).toBeInTheDocument());
    expect(screen.getByText("si_abc...")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("42 uses")).toBeInTheDocument();
    expect(screen.getByText("portfolio:read")).toBeInTheDocument();
    expect(screen.getByText("market:read")).toBeInTheDocument();
  });

  it("shows created/expires/last-used dates for active key", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByText(/Created 2026-01-10/)).toBeInTheDocument());
    expect(screen.getByText(/Expires 2026-04-10/)).toBeInTheDocument();
    expect(screen.getByText(/Last used 2026-02-01/)).toBeInTheDocument();
  });

  it("renders revoked key badge", async () => {
    mockApiKeysApi.list.mockResolvedValue([REVOKED_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Revoked")).toBeInTheDocument());
    expect(screen.getByText("Old Key")).toBeInTheDocument();
  });

  it("does not show action buttons for revoked keys", async () => {
    mockApiKeysApi.list.mockResolvedValue([REVOKED_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Old Key")).toBeInTheDocument());
    expect(screen.queryByTitle("Rotate key")).not.toBeInTheDocument();
    expect(screen.queryByTitle("Revoke key")).not.toBeInTheDocument();
    expect(screen.queryByTitle("Delete key")).not.toBeInTheDocument();
  });

  it("shows action buttons for active keys (rotate, revoke, delete)", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Rotate key")).toBeInTheDocument());
    expect(screen.getByTitle("Revoke key")).toBeInTheDocument();
    expect(screen.getByTitle("Delete key")).toBeInTheDocument();
  });

  // ── Show revoked toggle ───────────────────────────────────────────

  it("toggles showInactive when checkbox changes", async () => {
    mockApiKeysApi.list.mockResolvedValue([]);
    renderPage();
    const checkbox = screen.getByRole("checkbox");
    expect(checkbox).not.toBeChecked();
    fireEvent.click(checkbox);
    expect(checkbox).toBeChecked();
    await waitFor(() => expect(mockApiKeysApi.list).toHaveBeenCalledWith(false));
  });

  // ── Create form toggle ────────────────────────────────────────────

  it("shows create form when New Key button clicked", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    expect(screen.getByText("Create New API Key")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("e.g. My Trading Bot")).toBeInTheDocument();
  });

  it("hides create form when Cancel clicked", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    expect(screen.getByText("Create New API Key")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Cancel"));
    expect(screen.queryByText("Create New API Key")).not.toBeInTheDocument();
  });

  it("toggles create form off when New Key clicked again", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    expect(screen.getByText("Create New API Key")).toBeInTheDocument();
    fireEvent.click(screen.getByText("New Key"));
    expect(screen.queryByText("Create New API Key")).not.toBeInTheDocument();
  });

  // ── Create form inputs ────────────────────────────────────────────

  it("renders scope bundle buttons", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    expect(screen.getByText("Read Only")).toBeInTheDocument();
    expect(screen.getByText("Trading")).toBeInTheDocument();
    expect(screen.getByText("Full Access")).toBeInTheDocument();
  });

  it("renders scope descriptions", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    expect(screen.getByText("Read access to portfolio, analysis, market data")).toBeInTheDocument();
    expect(screen.getByText("Read/write portfolio, market data, paper trading")).toBeInTheDocument();
  });

  it("renders expiration select with options", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    const select = screen.getByDisplayValue("90 days");
    expect(select).toBeInTheDocument();
    expect(screen.getByText("30 days")).toBeInTheDocument();
    expect(screen.getByText("180 days")).toBeInTheDocument();
    expect(screen.getByText("1 year")).toBeInTheDocument();
  });

  it("allows selecting a scope bundle", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.click(screen.getByText("Trading"));
    const tradingBtn = screen.getByText("Trading").closest("button");
    expect(tradingBtn?.className).toContain("border-primary");
  });

  it("allows changing expiration", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    const select = screen.getByDisplayValue("90 days") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "365" } });
    expect(select.value).toBe("365");
  });

  it("disables Create Key button when name is empty", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    const btn = screen.getByText("Create Key").closest("button")!;
    expect(btn).toBeDisabled();
  });

  it("enables Create Key button when name is filled", () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    const btn = screen.getByText("Create Key").closest("button")!;
    expect(btn).not.toBeDisabled();
  });

  // ── Create mutation – success ─────────────────────────────────────

  it("calls apiKeysApi.create and shows new key on success", async () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    fireEvent.click(screen.getByText("Create Key"));

    await waitFor(() =>
      expect(mockApiKeysApi.create).toHaveBeenCalledWith({
        name: "Bot",
        scope_bundle: "read_only",
        expires_in_days: 90,
      })
    );

    await waitFor(() => expect(screen.getByText("Save your API key now")).toBeInTheDocument());
    expect(screen.getByText("si_secret_abc123")).toBeInTheDocument();
    expect(toast.success).toHaveBeenCalledWith("API key created — save it now!");
  });

  it("hides create form after successful creation", async () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    fireEvent.click(screen.getByText("Create Key"));

    await waitFor(() => expect(screen.getByText("Save your API key now")).toBeInTheDocument());
    expect(screen.queryByText("Create New API Key")).not.toBeInTheDocument();
  });

  // ── Create mutation – error ───────────────────────────────────────

  it("shows error toast on create failure", async () => {
    mockApiKeysApi.create.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    fireEvent.click(screen.getByText("Create Key"));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to create API key"));
  });

  // ── New key display ───────────────────────────────────────────────

  it("copies api key to clipboard when copy button clicked", async () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    fireEvent.click(screen.getByText("Create Key"));

    await waitFor(() => expect(screen.getByText("si_secret_abc123")).toBeInTheDocument());
    fireEvent.click(screen.getByTitle("Copy to clipboard"));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith("si_secret_abc123");
    expect(toast.success).toHaveBeenCalledWith("Copied to clipboard");
  });

  it("hides new key display when 'I've saved my key' clicked", async () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    fireEvent.click(screen.getByText("Create Key"));

    await waitFor(() => expect(screen.getByText("Save your API key now")).toBeInTheDocument());
    fireEvent.click(screen.getByText("I've saved my key"));
    expect(screen.queryByText("Save your API key now")).not.toBeInTheDocument();
  });

  it("clears new key result when New Key toggled again", async () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Bot" } });
    fireEvent.click(screen.getByText("Create Key"));
    await waitFor(() => expect(screen.getByText("Save your API key now")).toBeInTheDocument());

    fireEvent.click(screen.getByText("New Key"));
    expect(screen.queryByText("Save your API key now")).not.toBeInTheDocument();
  });

  // ── Rotate mutation ───────────────────────────────────────────────

  it("rotates key and shows new key on success", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Rotate key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Rotate key"));
    await waitFor(() => expect(mockApiKeysApi.rotate).toHaveBeenCalledWith("k1"));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("API key rotated — save the new key!"));
    expect(screen.getByText("si_rotated_xyz")).toBeInTheDocument();
  });

  it("shows error toast on rotate failure", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    mockApiKeysApi.rotate.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Rotate key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Rotate key"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to rotate key"));
  });

  // ── Revoke confirm flow ───────────────────────────────────────────

  it("shows confirm/cancel buttons when revoke icon clicked", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Revoke key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Revoke key"));
    expect(screen.getByText("Confirm")).toBeInTheDocument();
    const cancelButtons = screen.getAllByText("Cancel");
    expect(cancelButtons.length).toBeGreaterThanOrEqual(1);
  });

  it("cancels revoke when cancel clicked", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Revoke key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Revoke key"));
    expect(screen.getByText("Confirm")).toBeInTheDocument();
    const cancelButtons = screen.getAllByText("Cancel");
    fireEvent.click(cancelButtons[0]!);
    expect(screen.queryByText("Confirm")).not.toBeInTheDocument();
    expect(screen.getByTitle("Revoke key")).toBeInTheDocument();
  });

  it("revokes key on confirm", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Revoke key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Revoke key"));
    fireEvent.click(screen.getByText("Confirm"));
    await waitFor(() => expect(mockApiKeysApi.revoke).toHaveBeenCalledWith("k1"));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("API key revoked"));
  });

  it("shows error toast on revoke failure", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    mockApiKeysApi.revoke.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Revoke key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Revoke key"));
    fireEvent.click(screen.getByText("Confirm"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to revoke key"));
  });

  // ── Delete confirm flow ───────────────────────────────────────────

  it("shows Delete/Cancel buttons when delete icon clicked", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Delete key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Delete key"));
    expect(screen.getByText("Delete")).toBeInTheDocument();
  });

  it("cancels delete when cancel clicked", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Delete key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Delete key"));
    expect(screen.getByText("Delete")).toBeInTheDocument();
    const cancelButtons = screen.getAllByText("Cancel");
    fireEvent.click(cancelButtons[cancelButtons.length - 1]!);
    expect(screen.getByTitle("Delete key")).toBeInTheDocument();
  });

  it("deletes key on confirm", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Delete key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Delete key"));
    fireEvent.click(screen.getByText("Delete"));
    await waitFor(() => expect(mockApiKeysApi.delete).toHaveBeenCalledWith("k1"));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("API key deleted"));
  });

  it("shows error toast on delete failure", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY]);
    mockApiKeysApi.delete.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Delete key")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Delete key"));
    fireEvent.click(screen.getByText("Delete"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to delete key"));
  });

  // ── Multiple keys ─────────────────────────────────────────────────

  it("renders multiple keys", async () => {
    mockApiKeysApi.list.mockResolvedValue([ACTIVE_KEY, { ...REVOKED_KEY, key_id: "k3", name: "Another" }]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Trading Bot")).toBeInTheDocument());
    expect(screen.getByText("Another")).toBeInTheDocument();
  });

  // ── Key without optional fields ───────────────────────────────────

  it("renders key without expires_at or last_used_at gracefully", async () => {
    const minimal = { ...ACTIVE_KEY, expires_at: undefined, last_used_at: undefined };
    mockApiKeysApi.list.mockResolvedValue([minimal]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Trading Bot")).toBeInTheDocument());
    expect(screen.queryByText(/Expires/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Last used/)).not.toBeInTheDocument();
  });

  // ── Create with different scope + expiry ──────────────────────────

  it("creates key with selected scope bundle and expiration", async () => {
    renderPage();
    fireEvent.click(screen.getByText("New Key"));
    fireEvent.change(screen.getByPlaceholderText("e.g. My Trading Bot"), { target: { value: "Full Bot" } });
    fireEvent.click(screen.getByText("Full Access"));
    fireEvent.change(screen.getByDisplayValue("90 days"), { target: { value: "365" } });
    fireEvent.click(screen.getByText("Create Key"));

    await waitFor(() =>
      expect(mockApiKeysApi.create).toHaveBeenCalledWith({
        name: "Full Bot",
        scope_bundle: "full_access",
        expires_in_days: 365,
      })
    );
  });
});
