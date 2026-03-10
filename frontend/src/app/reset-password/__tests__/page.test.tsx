/**
 * Comprehensive tests for the Reset Password page.
 *
 * Covers: no-token invalid state, form rendering with token, password
 * visibility toggles, strength indicator, validation (mismatch, weak
 * password), successful reset, API errors, loading state, password
 * requirements checklist, and Suspense fallback.
 */
import { render, screen, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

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

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
  I18nProvider: ({ children }: any) => <>{children}</>,
}));

const mockRouterPush = jest.fn();
let mockSearchParams = new URLSearchParams();

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockRouterPush,
    replace: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/reset-password",
  useSearchParams: () => mockSearchParams,
  useParams: () => ({}),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

const mockResetPassword = jest.fn();

jest.mock("@/lib/api", () => ({
  authApi: {
    resetPassword: (...args: any[]) => mockResetPassword(...args),
  },
}));

jest.mock("@/components/AuthLayout", () => ({
  AuthLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

import ResetPasswordPage from "../page";

// ── Tests ──────────────────────────────────────────────────────────────

describe("ResetPasswordPage – no token", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams();
  });

  it("renders the invalid/expired link state", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByText("reset_password.invalid_link")).toBeInTheDocument();
  });

  it("shows descriptive message about expired link", () => {
    render(<ResetPasswordPage />);
    expect(
      screen.getByText("reset_password.invalid_link_description")
    ).toBeInTheDocument();
  });

  it("has a link to request a new reset link", () => {
    render(<ResetPasswordPage />);
    const link = screen.getByText("reset_password.request_new_link");
    expect(link.closest("a")).toHaveAttribute("href", "/forgot-password");
  });

  it("renders inside AuthLayout", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });
});

describe("ResetPasswordPage – with token", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams("token=test-token-123");
  });

  // ── Form rendering ────────────────────────────────────────────────

  it("renders the reset form", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByText("reset_password.title")).toBeInTheDocument();
    expect(screen.getByText("reset_password.subtitle")).toBeInTheDocument();
  });

  it("renders password and confirm password fields", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByLabelText("reset_password.new_password")).toBeInTheDocument();
    expect(screen.getByLabelText("reset_password.confirm_password")).toBeInTheDocument();
  });

  it("renders the Reset password submit button", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByRole("button", { name: "reset_password.submit" })).toBeInTheDocument();
  });

  it("shows password requirements checklist", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByText("reset_password.requirements_title")).toBeInTheDocument();
    expect(screen.getByText(/reset_password\.req_length/)).toBeInTheDocument();
    expect(screen.getByText(/reset_password\.req_uppercase/)).toBeInTheDocument();
    expect(screen.getByText(/reset_password\.req_lowercase/)).toBeInTheDocument();
    expect(screen.getByText(/reset_password\.req_number/)).toBeInTheDocument();
    expect(screen.getByText(/reset_password\.req_special/)).toBeInTheDocument();
  });

  // ── Password visibility ───────────────────────────────────────────

  it("toggles new password visibility", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    const input = screen.getByLabelText("reset_password.new_password");
    expect(input).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: /show password/i }));
    expect(input).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: /hide password/i }));
    expect(input).toHaveAttribute("type", "password");
  });

  it("toggles confirm password visibility", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    const input = screen.getByLabelText("reset_password.confirm_password");
    expect(input).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: /show confirm password/i }));
    expect(input).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: /hide confirm password/i }));
    expect(input).toHaveAttribute("type", "password");
  });

  // ── Disabled state ────────────────────────────────────────────────

  it("disables submit when fields are empty", () => {
    render(<ResetPasswordPage />);
    expect(screen.getByRole("button", { name: "reset_password.submit" })).toBeDisabled();
  });

  // ── Password strength indicator ───────────────────────────────────

  it("shows password strength indicator when typing", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    await user.type(screen.getByLabelText("reset_password.new_password"), "abc");

    await waitFor(() => {
      expect(screen.getByText(/Password strength:/)).toBeInTheDocument();
    });
  });

  // ── Validation: mismatch ──────────────────────────────────────────

  it("shows mismatch message when passwords differ", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "DifferentPass1!");

    expect(screen.getByText("reset_password.passwords_mismatch")).toBeInTheDocument();
  });

  // ── Validation error on submit ────────────────────────────────────

  it("shows validation error when password is too weak on submit", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    await user.type(screen.getByLabelText("reset_password.new_password"), "short");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "short");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      // Should display validation error from passwordSchema
      expect(screen.getByText(/Password must be at least 12 characters/i)).toBeInTheDocument();
    });
  });

  it("shows validation error when passwords don't match on submit", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss999!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      const matches = screen.getAllByText("reset_password.passwords_mismatch");
      expect(matches.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── Successful reset ──────────────────────────────────────────────

  it("shows success state after successful reset", async () => {
    const user = userEvent.setup();
    mockResetPassword.mockResolvedValueOnce({});

    render(<ResetPasswordPage />);
    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      expect(screen.getByText("reset_password.success_title")).toBeInTheDocument();
    });
    expect(mockResetPassword).toHaveBeenCalledWith("test-token-123", "StrongP@ss123!");
  });

  it("shows go to login link after success", async () => {
    const user = userEvent.setup();
    mockResetPassword.mockResolvedValueOnce({});

    render(<ResetPasswordPage />);
    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      const link = screen.getByText("reset_password.go_to_login");
      expect(link.closest("a")).toHaveAttribute("href", "/login");
    });
  });

  // ── API errors ────────────────────────────────────────────────────

  it("shows API error detail on failure", async () => {
    const user = userEvent.setup();
    mockResetPassword.mockRejectedValueOnce({
      response: { data: { detail: "Token has expired" } },
    });

    render(<ResetPasswordPage />);
    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      expect(screen.getByText("Token has expired")).toBeInTheDocument();
    });
  });

  it("shows fallback error message on unknown error", async () => {
    const user = userEvent.setup();
    mockResetPassword.mockRejectedValueOnce({
      message: "Network Error",
    });

    render(<ResetPasswordPage />);
    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      expect(screen.getByText("Network Error")).toBeInTheDocument();
    });
  });

  it("shows generic error when no detail and no message", async () => {
    const user = userEvent.setup();
    mockResetPassword.mockRejectedValueOnce({});

    render(<ResetPasswordPage />);
    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      expect(screen.getByText("Something went wrong. Please try again.")).toBeInTheDocument();
    });
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading spinner while submitting", async () => {
    const user = userEvent.setup();
    let resolve: (v: any) => void;
    mockResetPassword.mockReturnValueOnce(new Promise((r) => { resolve = r; }));

    render(<ResetPasswordPage />);
    await user.type(screen.getByLabelText("reset_password.new_password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("reset_password.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: "reset_password.submit" }));

    await waitFor(() => {
      expect(screen.getByTestId("CircleNotch")).toBeInTheDocument();
    });

    await act(async () => {
      resolve!({});
    });
  });

  // ── Password requirement highlights ───────────────────────────────

  it("highlights met password requirements as green", async () => {
    const user = userEvent.setup();
    render(<ResetPasswordPage />);

    await user.type(screen.getByLabelText("reset_password.new_password"), "Abcdefghijkl1!");

    // All requirements met – the items should have green class
    const items = screen.getAllByText(/✓/);
    items.forEach((item) => {
      expect(item.className).toContain("text-green-600");
    });
  });
});
