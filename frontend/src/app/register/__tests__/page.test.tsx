/**
 * Comprehensive tests for the Register page.
 *
 * Covers: rendering, form fields, validation errors, password visibility
 * toggle, country selection, terms checkbox, successful registration,
 * API error handling (string, array, object detail), loading state,
 * and navigation links.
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
  usePathname: () => "/register",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({}),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

const mockAuthApiRegister = jest.fn();
const mockLogin = jest.fn();

jest.mock("@/lib/api", () => ({
  authApi: {
    register: (...args: any[]) => mockAuthApiRegister(...args),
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

import RegisterPage from "../page";

// ── Helpers ────────────────────────────────────────────────────────────

async function fillFullForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("auth.first_name"), "John");
  await user.type(screen.getByLabelText("auth.last_name"), "Doe");
  await user.type(screen.getByLabelText("auth.username"), "johndoe123");
  await user.type(screen.getByLabelText("auth.email"), "john@test.com");
  await user.selectOptions(screen.getByLabelText("auth.country"), "US");
  await user.type(screen.getByLabelText("auth.password"), "StrongP@ss123!");
  await user.type(screen.getByLabelText("auth.confirm_password"), "StrongP@ss123!");
  await user.click(screen.getByLabelText(/auth\.accept_terms/));
}

// ── Tests ──────────────────────────────────────────────────────────────

describe("RegisterPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ── Rendering ──────────────────────────────────────────────────────

  it("renders heading and subtitle", () => {
    render(<RegisterPage />);
    expect(screen.getByRole("heading", { name: "auth.create_account" })).toBeInTheDocument();
    expect(screen.getByText("auth.start_free_trial")).toBeInTheDocument();
  });

  it("renders all form fields", () => {
    render(<RegisterPage />);
    expect(screen.getByLabelText("auth.first_name")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.last_name")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.username")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.email")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.country")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.password")).toBeInTheDocument();
    expect(screen.getByLabelText("auth.confirm_password")).toBeInTheDocument();
  });

  it("renders the logo and theme toggle", () => {
    render(<RegisterPage />);
    expect(screen.getByTestId("logo")).toBeInTheDocument();
    expect(screen.getByTestId("theme-toggle")).toBeInTheDocument();
  });

  it("has a create account submit button", () => {
    render(<RegisterPage />);
    expect(screen.getByRole("button", { name: /auth\.create_account/i })).toBeInTheDocument();
  });

  it("renders password hint text", () => {
    render(<RegisterPage />);
    expect(screen.getByText("auth.password_requirements")).toBeInTheDocument();
  });

  // ── Navigation links ──────────────────────────────────────────────

  it("has a link to login page", () => {
    render(<RegisterPage />);
    const link = screen.getByText("auth.sign_in");
    expect(link.closest("a")).toHaveAttribute("href", "/login");
  });

  it("has links to terms and privacy", () => {
    render(<RegisterPage />);
    expect(screen.getByText("auth.terms_of_service").closest("a")).toHaveAttribute("href", "/terms");
    expect(screen.getByText("auth.privacy_policy").closest("a")).toHaveAttribute("href", "/privacy");
  });

  // ── Country selector ──────────────────────────────────────────────

  it("renders all country options", () => {
    render(<RegisterPage />);
    const select = screen.getByLabelText("auth.country");
    expect(select).toBeInTheDocument();
    expect(screen.getByText("United States")).toBeInTheDocument();
    expect(screen.getByText("United Kingdom")).toBeInTheDocument();
    expect(screen.getByText("Spain")).toBeInTheDocument();
    expect(screen.getByText("Japan")).toBeInTheDocument();
  });

  // ── Password visibility toggle ────────────────────────────────────

  it("toggles password visibility", async () => {
    const user = userEvent.setup();
    render(<RegisterPage />);

    const input = screen.getByLabelText("auth.password");
    expect(input).toHaveAttribute("type", "password");

    await user.click(screen.getByRole("button", { name: /show password/i }));
    expect(input).toHaveAttribute("type", "text");

    await user.click(screen.getByRole("button", { name: /hide password/i }));
    expect(input).toHaveAttribute("type", "password");
  });

  // ── Validation errors ─────────────────────────────────────────────

  it("shows validation errors on empty submit", async () => {
    const user = userEvent.setup();
    render(<RegisterPage />);

    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(screen.getByText(/Username must be at least 3 characters/i)).toBeInTheDocument();
    });
  });

  it("shows username validation for invalid characters", async () => {
    const user = userEvent.setup();
    render(<RegisterPage />);

    await user.type(screen.getByLabelText("auth.username"), "a b");
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(screen.getByText(/Username can only contain letters, numbers, and underscores/i)).toBeInTheDocument();
    });
  });

  it("shows terms acceptance error", async () => {
    const user = userEvent.setup();
    render(<RegisterPage />);

    await user.type(screen.getByLabelText("auth.username"), "johndoe");
    await user.type(screen.getByLabelText("auth.email"), "john@test.com");
    await user.selectOptions(screen.getByLabelText("auth.country"), "US");
    await user.type(screen.getByLabelText("auth.password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("auth.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(screen.getByText(/You must accept the terms and conditions/i)).toBeInTheDocument();
    });
  });

  // ── Successful registration ───────────────────────────────────────

  it("submits form, shows success toast, and redirects to login", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockResolvedValueOnce({ message: "Account created" });

    render(<RegisterPage />);
    await fillFullForm(user);
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockAuthApiRegister).toHaveBeenCalledWith(
        expect.objectContaining({
          username: "johndoe123",
          email: "john@test.com",
          password: "StrongP@ss123!",
          first_name: "John",
          last_name: "Doe",
          country_code: "US",
          jurisdiction: "us",
          accepted_terms: true,
        })
      );
    });

    await waitFor(() => {
      expect(mockToast.success).toHaveBeenCalledWith(
        "auth.account_created"
      );
    });
    expect(mockRouterPush).toHaveBeenCalledWith("/login");
  });

  it("derives EU jurisdiction for European countries", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockResolvedValueOnce({ message: "OK" });

    render(<RegisterPage />);
    await user.type(screen.getByLabelText("auth.username"), "johndoe123");
    await user.type(screen.getByLabelText("auth.email"), "john@test.com");
    await user.selectOptions(screen.getByLabelText("auth.country"), "ES");
    await user.type(screen.getByLabelText("auth.password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("auth.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByLabelText(/auth\.accept_terms/));
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockAuthApiRegister).toHaveBeenCalledWith(
        expect.objectContaining({
          country_code: "ES",
          jurisdiction: "eu",
        })
      );
    });
  });

  // ── API error handling ────────────────────────────────────────────

  it("shows string error from API", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockRejectedValueOnce({
      response: { data: { detail: "Email already registered" } },
    });

    render(<RegisterPage />);
    await fillFullForm(user);
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Email already registered");
    });
  });

  it("shows array validation errors from API", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockRejectedValueOnce({
      response: {
        data: {
          detail: [
            { msg: "Username too short" },
            { msg: "Invalid email format" },
          ],
        },
      },
    });

    render(<RegisterPage />);
    await fillFullForm(user);
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Username too short, Invalid email format");
    });
  });

  it("shows object detail.message from API", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockRejectedValueOnce({
      response: { data: { detail: { message: "Server overloaded" } } },
    });

    render(<RegisterPage />);
    await fillFullForm(user);
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Server overloaded");
    });
  });

  it("shows default error when no detail", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockRejectedValueOnce({
      response: { data: {} },
    });

    render(<RegisterPage />);
    await fillFullForm(user);
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockToast.error).toHaveBeenCalledWith("Failed to create account");
    });
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading state while submitting", async () => {
    const user = userEvent.setup();
    let resolve: (v: any) => void;
    mockAuthApiRegister.mockReturnValueOnce(new Promise((r) => { resolve = r; }));

    render(<RegisterPage />);
    await fillFullForm(user);
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(screen.getByText("auth.creating_account")).toBeInTheDocument();
    });

    // Button should be disabled during loading
    expect(screen.getByRole("button", { name: /auth\.creating_account/i })).toBeDisabled();

    await act(async () => {
      resolve!({ message: "OK" });
    });
  });

  // ── Optional fields ───────────────────────────────────────────────

  it("submits without optional first/last name", async () => {
    const user = userEvent.setup();
    mockAuthApiRegister.mockResolvedValueOnce({ message: "OK" });

    render(<RegisterPage />);
    await user.type(screen.getByLabelText("auth.username"), "johndoe123");
    await user.type(screen.getByLabelText("auth.email"), "john@test.com");
    await user.selectOptions(screen.getByLabelText("auth.country"), "US");
    await user.type(screen.getByLabelText("auth.password"), "StrongP@ss123!");
    await user.type(screen.getByLabelText("auth.confirm_password"), "StrongP@ss123!");
    await user.click(screen.getByLabelText(/auth\.accept_terms/));
    await user.click(screen.getByRole("button", { name: /auth\.create_account/i }));

    await waitFor(() => {
      expect(mockAuthApiRegister).toHaveBeenCalledWith(
        expect.objectContaining({
          first_name: undefined,
          last_name: undefined,
        })
      );
    });
  });
});
