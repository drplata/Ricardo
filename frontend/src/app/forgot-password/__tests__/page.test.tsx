/**
 * Comprehensive tests for the Forgot Password page.
 *
 * Covers: rendering, form submission, success state, error state (always
 * shows success to prevent enumeration), loading state, "try again"
 * reset, navigation links, and disabled button state.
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

jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: jest.fn(),
    replace: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/forgot-password",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

const mockForgotPassword = jest.fn();

jest.mock("@/lib/api", () => ({
  authApi: {
    forgotPassword: (...args: any[]) => mockForgotPassword(...args),
  },
}));

jest.mock("@/components/AuthLayout", () => ({
  AuthLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));

import ForgotPasswordPage from "../page";

// ── Tests ──────────────────────────────────────────────────────────────

describe("ForgotPasswordPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ── Initial rendering ─────────────────────────────────────────────

  it("renders the forgot password form", () => {
    render(<ForgotPasswordPage />);
    expect(screen.getByText("forgot_password.title")).toBeInTheDocument();
    expect(screen.getByText("forgot_password.subtitle")).toBeInTheDocument();
  });

  it("renders inside AuthLayout", () => {
    render(<ForgotPasswordPage />);
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders email input field", () => {
    render(<ForgotPasswordPage />);
    expect(screen.getByLabelText("forgot_password.email_address")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("forgot_password.enter_email")).toBeInTheDocument();
  });

  it("renders the Reset password submit button", () => {
    render(<ForgotPasswordPage />);
    expect(screen.getByRole("button", { name: /forgot_password\.reset_password/i })).toBeInTheDocument();
  });

  // ── Disabled button ───────────────────────────────────────────────

  it("disables submit button when email is empty", () => {
    render(<ForgotPasswordPage />);
    expect(screen.getByRole("button", { name: /forgot_password\.reset_password/i })).toBeDisabled();
  });

  it("enables submit button when email is entered", async () => {
    const user = userEvent.setup();
    render(<ForgotPasswordPage />);

    await user.type(screen.getByLabelText("forgot_password.email_address"), "user@test.com");
    expect(screen.getByRole("button", { name: /forgot_password\.reset_password/i })).not.toBeDisabled();
  });

  // ── Successful submission ─────────────────────────────────────────

  it("shows success state after submitting email", async () => {
    const user = userEvent.setup();
    mockForgotPassword.mockResolvedValueOnce({});

    render(<ForgotPasswordPage />);
    await user.type(screen.getByLabelText("forgot_password.email_address"), "user@test.com");
    await user.click(screen.getByRole("button", { name: /forgot_password\.reset_password/i }));

    await waitFor(() => {
      expect(screen.getByText("forgot_password.check_email")).toBeInTheDocument();
    });
    expect(mockForgotPassword).toHaveBeenCalledWith("user@test.com");
  });

  it("shows return to login link after success", async () => {
    const user = userEvent.setup();
    mockForgotPassword.mockResolvedValueOnce({});

    render(<ForgotPasswordPage />);
    await user.type(screen.getByLabelText("forgot_password.email_address"), "user@test.com");
    await user.click(screen.getByRole("button", { name: /forgot_password\.reset_password/i }));

    await waitFor(() => {
      expect(screen.getByText("forgot_password.return_to_login")).toBeInTheDocument();
    });
    expect(screen.getByText("forgot_password.return_to_login").closest("a")).toHaveAttribute("href", "/login");
  });

  // ── Always success on error (prevent enumeration) ─────────────────

  it("shows success even when API throws (prevent email enumeration)", async () => {
    const user = userEvent.setup();
    mockForgotPassword.mockRejectedValueOnce(new Error("User not found"));

    render(<ForgotPasswordPage />);
    await user.type(screen.getByLabelText("forgot_password.email_address"), "nonexistent@test.com");
    await user.click(screen.getByRole("button", { name: /forgot_password\.reset_password/i }));

    await waitFor(() => {
      expect(screen.getByText("forgot_password.check_email")).toBeInTheDocument();
    });
  });

  // ── "Try again" flow ──────────────────────────────────────────────

  it("allows user to try again from success state", async () => {
    const user = userEvent.setup();
    mockForgotPassword.mockResolvedValueOnce({});

    render(<ForgotPasswordPage />);
    await user.type(screen.getByLabelText("forgot_password.email_address"), "user@test.com");
    await user.click(screen.getByRole("button", { name: /forgot_password\.reset_password/i }));

    await waitFor(() => {
      expect(screen.getByText("forgot_password.check_email")).toBeInTheDocument();
    });

    // Click "try again"
    await user.click(screen.getByText("forgot_password.try_again"));

    // Should be back to the form state with empty email
    expect(screen.getByText("forgot_password.title")).toBeInTheDocument();
    expect(screen.getByLabelText("forgot_password.email_address")).toHaveValue("");
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading spinner while submitting", async () => {
    const user = userEvent.setup();
    let resolve: (v: any) => void;
    mockForgotPassword.mockReturnValueOnce(new Promise((r) => { resolve = r; }));

    render(<ForgotPasswordPage />);
    await user.type(screen.getByLabelText("forgot_password.email_address"), "user@test.com");
    await user.click(screen.getByRole("button", { name: /forgot_password\.reset_password/i }));

    // The button should show a spinner (CircleNotch icon) instead of text
    await waitFor(() => {
      expect(screen.getByTestId("CircleNotch")).toBeInTheDocument();
    });

    // Button should be disabled during loading
    const buttons = screen.getAllByRole("button");
    const submitBtn = buttons.find(b => b.getAttribute("type") === "submit");
    expect(submitBtn).toBeDisabled();

    await act(async () => {
      resolve!({});
    });
  });

  // ── Spam folder hint ──────────────────────────────────────────────

  it("shows spam folder hint in success state", async () => {
    const user = userEvent.setup();
    mockForgotPassword.mockResolvedValueOnce({});

    render(<ForgotPasswordPage />);
    await user.type(screen.getByLabelText("forgot_password.email_address"), "user@test.com");
    await user.click(screen.getByRole("button", { name: /forgot_password\.reset_password/i }));

    await waitFor(() => {
      expect(screen.getByText("forgot_password.didnt_receive")).toBeInTheDocument();
    });
  });
});
