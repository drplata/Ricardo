/**
 * Comprehensive tests for the Login page.
 *
 * Covers: rendering, form validation, credential submission, error parsing
 * (credentials, locked, inactive, 2FA, network, unknown, 403), error banner
 * dismiss, 2FA flow, password visibility toggle, navigation links,
 * and loading states.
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
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockRouterPush,
    replace: jest.fn(),
    back: jest.fn(),
    forward: jest.fn(),
    refresh: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/login",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

const mockLogin = jest.fn();
const mockAuthApiLogin = jest.fn();

jest.mock("@/lib/api", () => ({
  authApi: {
    login: (...args: any[]) => mockAuthApiLogin(...args),
  },
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      token: null,
      user: null,
      isAuthenticated: false,
      login: mockLogin,
      logout: jest.fn(),
    };
    return selector ? selector(state) : state;
  }),
}));

jest.mock("@/components/ui/Logo", () => ({
  Logo: () => <div data-testid="logo"><img alt="Strategy Investor" /></div>,
}));
jest.mock("@/components/ui/ThemeToggle", () => ({
  ThemeToggle: () => <div data-testid="theme-toggle" />,
}));

import LoginPage from "../page";

// ── Helpers ────────────────────────────────────────────────────────────

async function fillAndSubmit(
  user: ReturnType<typeof userEvent.setup>,
  email = "test@test.com",
  password = "password123"
) {
  await user.type(screen.getByLabelText("auth.email"), email);
  await user.type(screen.getByLabelText("auth.password"), password);
  await user.click(screen.getByRole("button", { name: /auth\.sign_in/i }));
}

// ── Tests ──────────────────────────────────────────────────────────────

describe("LoginPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ── Rendering ──────────────────────────────────────────────────────

  it("renders the login form with heading and subtitle", () => {
    render(<LoginPage />);
    expect(screen.getByText("auth.welcome_back")).toBeInTheDocument();
    expect(screen.getByText("auth.sign_in_to_account")).toBeInTheDocument();
  });

  it("renders email and password fields", () => {
    render(<LoginPage />);
    expect(screen.getByLabelText("auth.email")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.password")).toBeInTheDocument();
  });

  it("renders the sign in button", () => {
    render(<LoginPage />);
    expect(screen.getByRole("button", { name: /auth\.sign_in/i })).toBeInTheDocument();
  });

  it("renders the logo", () => {
    render(<LoginPage />);
    expect(screen.getByAltText("Strategy Investor")).toBeInTheDocument();
  });

  it("renders the theme toggle", () => {
    render(<LoginPage />);
    expect(screen.getByTestId("theme-toggle")).toBeInTheDocument();
  });

  // ── Navigation links ──────────────────────────────────────────────

  it("has a link to register page", () => {
    render(<LoginPage />);
    const link = screen.getByText("auth.sign_up");
    expect(link.closest("a")).toHaveAttribute("href", "/register");
  });

  it("has a forgot password link", () => {
    render(<LoginPage />);
    const link = screen.getByText("auth.forgot_password");
    expect(link.closest("a")).toHaveAttribute("href", "/forgot-password");
  });

  // ── Password visibility ───────────────────────────────────────────

  it("toggles password visibility on and off", async () => {
    const user = userEvent.setup();
    render(<LoginPage />);

    const input = screen.getByLabelText("auth.password");
    expect(input).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: /show password/i }));
    expect(input).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: /hide password/i }));
    expect(input).toHaveAttribute("type", "password");
  });

  // ── Form validation ───────────────────────────────────────────────

  it("shows validation errors on empty submit", async () => {
    const user = userEvent.setup();
    render(<LoginPage />);

    await user.click(screen.getByRole("button", { name: /auth\.sign_in/i }));

    await waitFor(() => {
      expect(screen.getByText(/please enter a valid email/i)).toBeInTheDocument();
    });
  });

  it("shows password required error when only email provided", async () => {
    const user = userEvent.setup();
    render(<LoginPage />);

    await user.type(screen.getByLabelText("auth.email"), "user@test.com");
    await user.click(screen.getByRole("button", { name: /auth\.sign_in/i }));

    await waitFor(() => {
      expect(screen.getByText(/password is required/i)).toBeInTheDocument();
    });
  });

  // ── Successful login ──────────────────────────────────────────────

  it("submits form and redirects on success", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockResolvedValueOnce({
      access_token: "tok",
      refresh_token: "ref",
      user: { id: "1", email: "test@test.com", name: "Test" },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(mockAuthApiLogin).toHaveBeenCalledWith("test@test.com", "password123", undefined);
    });
    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith("tok", "ref", expect.objectContaining({ email: "test@test.com" }));
    });
    await waitFor(() => {
      expect(mockRouterPush).toHaveBeenCalledWith("/dashboard");
    });
    expect(mockToast.success).toHaveBeenCalledWith("auth.welcome_back_toast");
  });

  // ── Error: credentials ────────────────────────────────────────────

  it("shows credentials error banner on invalid login", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "Invalid email or password" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Invalid email or password")).toBeInTheDocument();
      expect(screen.getByText("Please check your credentials and try again.")).toBeInTheDocument();
    });
    expect(mockToast.error).toHaveBeenCalledWith("Invalid email or password");
  });

  it("shows credentials error for 'invalid credentials' detail", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "Invalid credentials" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Invalid email or password")).toBeInTheDocument();
    });
  });

  // ── Error: locked account ─────────────────────────────────────────

  it("shows locked account error with reset password link", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 429, data: { detail: "Account locked due to too many attempts" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Account temporarily locked")).toBeInTheDocument();
    });
    expect(screen.getByText("Reset your password")).toBeInTheDocument();
  });

  it("preserves detail when locked message includes 'minute'", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 429, data: { detail: "Account locked. Try again in 15 minutes." }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Account temporarily locked")).toBeInTheDocument();
      expect(screen.getByText("Account locked. Try again in 15 minutes.")).toBeInTheDocument();
    });
  });

  // ── Error: inactive / email not verified ──────────────────────────

  it("shows inactive account error", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 403, data: { detail: "Account is inactive" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Account is inactive")).toBeInTheDocument();
    });
  });

  it("shows suspended account error", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 403, data: { detail: "Account is suspended" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Account is inactive")).toBeInTheDocument();
    });
  });

  it("shows email-not-verified error with resend link", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 403, data: { detail: "Email not verified. Please verify your email." }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Email not verified")).toBeInTheDocument();
    });
    const resendBtn = screen.getByText("auth.resend_verification");
    expect(resendBtn).toBeInTheDocument();

    // Click resend → navigates
    await user.click(resendBtn);
    expect(mockRouterPush).toHaveBeenCalledWith("/resend-verification");
  });

  // ── Error: 2FA required ───────────────────────────────────────────

  it("shows 2FA input when server requires it via header", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "2FA code required" }, headers: { "x-2fa-required": "true" } },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByLabelText("auth.two_factor_title")).toBeInTheDocument();
    });
    expect(screen.getByText("auth.two_factor_prompt")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /auth\.verify_sign_in/i })).toBeInTheDocument();
  });

  it("disables submit when 2FA code is incomplete", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "TOTP required" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByLabelText("auth.two_factor_title")).toBeInTheDocument();
    });

    const submitBtn = screen.getByRole("button", { name: /auth\.verify_sign_in/i });
    expect(submitBtn).toBeDisabled();

    await user.type(screen.getByLabelText("auth.two_factor_title"), "123456");
    expect(submitBtn).not.toBeDisabled();
  });

  it("submits 2FA code on second attempt", async () => {
    const user = userEvent.setup();

    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "2FA code required" }, headers: { "x-2fa-required": "true" } },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByLabelText("auth.two_factor_title")).toBeInTheDocument();
    });

    mockAuthApiLogin.mockResolvedValueOnce({
      access_token: "tok",
      refresh_token: "ref",
      user: { id: "1", email: "test@test.com" },
    });

    await user.type(screen.getByLabelText("auth.two_factor_title"), "123456");
    await user.click(screen.getByRole("button", { name: /auth\.verify_sign_in/i }));

    await waitFor(() => {
      expect(mockAuthApiLogin).toHaveBeenLastCalledWith("test@test.com", "password123", "123456");
    });
  });

  it("strips non-digit characters from 2FA input", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "2FA required" }, headers: { "x-2fa-required": "true" } },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByLabelText("auth.two_factor_title")).toBeInTheDocument();
    });

    const totpInput = screen.getByLabelText("auth.two_factor_title");
    await user.type(totpInput, "12ab34");
    expect(totpInput).toHaveValue("1234");
  });

  // ── Error: network ────────────────────────────────────────────────

  it("shows network error when no response", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce(new Error("Network Error"));

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Unable to connect to server")).toBeInTheDocument();
      expect(screen.getByText("Please check your internet connection and try again.")).toBeInTheDocument();
    });
  });

  // ── Error: 403 with object detail ─────────────────────────────────

  it("shows access denied on 403 with object detail", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 403, data: { detail: { message: "Restricted access" } }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Access denied")).toBeInTheDocument();
      expect(screen.getByText("Restricted access")).toBeInTheDocument();
    });
  });

  it("shows default message on 403 with null detail", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 403, data: { detail: null }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Access denied")).toBeInTheDocument();
    });
  });

  // ── Error: unknown ────────────────────────────────────────────────

  it("shows unknown error for unrecognized detail string", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 500, data: { detail: "Something weird happened" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Something weird happened")).toBeInTheDocument();
    });
  });

  it("shows generic error when no detail and non-403 status", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 500, data: {}, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Login failed")).toBeInTheDocument();
      expect(screen.getByText("An unexpected error occurred. Please try again.")).toBeInTheDocument();
    });
  });

  // ── Error banner dismiss ──────────────────────────────────────────

  it("dismisses error banner when X is clicked", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "Invalid credentials" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Invalid email or password")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Dismiss error" }));
    expect(screen.queryByText("Invalid email or password")).not.toBeInTheDocument();
  });

  it("clears error when user types in email input", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "Invalid email or password" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Invalid email or password")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("auth.email"), "x");
    expect(screen.queryByText("Invalid email or password")).not.toBeInTheDocument();
  });

  it("clears error when user types in password input", async () => {
    const user = userEvent.setup();
    mockAuthApiLogin.mockRejectedValueOnce({
      response: { status: 401, data: { detail: "Invalid email or password" }, headers: {} },
    });

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("Invalid email or password")).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText("auth.password"), "x");
    expect(screen.queryByText("Invalid email or password")).not.toBeInTheDocument();
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading state while submitting", async () => {
    const user = userEvent.setup();
    let resolveLogin: (v: any) => void;
    mockAuthApiLogin.mockReturnValueOnce(
      new Promise((res) => { resolveLogin = res; })
    );

    render(<LoginPage />);
    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByText("auth.signing_in")).toBeInTheDocument();
    });

    await act(async () => {
      resolveLogin!({ access_token: "t", refresh_token: "r", user: {} });
    });
  });
});
