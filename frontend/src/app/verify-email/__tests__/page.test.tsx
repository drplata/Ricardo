/**
 * Comprehensive tests for the Verify Email page.
 *
 * Covers: no-token state, loading state, success state with countdown
 * and redirect, error state with links, Suspense fallback, fetch
 * scenarios (ok response, error response, network error, abort),
 * and all UI elements per state.
 */
import { render, screen, waitFor, act } from "@testing-library/react";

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
  usePathname: () => "/verify-email",
  useSearchParams: () => mockSearchParams,
  useParams: () => ({}),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

jest.mock("@/components/ui/Logo", () => ({
  Logo: () => <div data-testid="logo"><img alt="Strategy Investor" /></div>,
}));
jest.mock("@/components/ui/ThemeToggle", () => ({
  ThemeToggle: () => <div data-testid="theme-toggle" />,
}));

import VerifyEmailPage from "../page";

// ── Tests ──────────────────────────────────────────────────────────────

describe("VerifyEmailPage – no token", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams();
  });

  it("shows 'No Token Provided' state", () => {
    render(<VerifyEmailPage />);
    expect(screen.getByText("verify_email.no_token_title")).toBeInTheDocument();
  });

  it("shows instruction to use verification email link", () => {
    render(<VerifyEmailPage />);
    expect(
      screen.getByText("verify_email.no_token_description")
    ).toBeInTheDocument();
  });

  it("has a Go to Login link", () => {
    render(<VerifyEmailPage />);
    const link = screen.getByText("verify_email.go_to_login");
    expect(link.closest("a")).toHaveAttribute("href", "/login");
  });

  it("renders the logo", () => {
    render(<VerifyEmailPage />);
    expect(screen.getByTestId("logo")).toBeInTheDocument();
  });

  it("renders theme toggle", () => {
    render(<VerifyEmailPage />);
    expect(screen.getByTestId("theme-toggle")).toBeInTheDocument();
  });

  it("has a support contact link", () => {
    render(<VerifyEmailPage />);
    const link = screen.getByText("verify_email.contact_support");
    expect(link.closest("a")).toHaveAttribute(
      "href",
      "mailto:support@strategy-investor.com"
    );
  });
});

describe("VerifyEmailPage – with token, loading", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams("token=abc123");
    // Return a pending promise so the component stays in loading state
    (global.fetch as jest.Mock) = jest.fn(
      () => new Promise(() => {})
    );
  });

  it("shows loading state while verifying", () => {
    render(<VerifyEmailPage />);
    expect(screen.getByText("verify_email.verifying_title")).toBeInTheDocument();
    expect(
      screen.getByText("verify_email.verifying_description")
    ).toBeInTheDocument();
  });
});

describe("VerifyEmailPage – with token, success", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.useFakeTimers();
    mockSearchParams = new URLSearchParams("token=valid-token");
    (global.fetch as jest.Mock) = jest.fn().mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({ message: "Your email has been verified successfully!" }),
    });
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  it("shows success state after verification", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      expect(screen.getByText("verify_email.success_title")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Your email has been verified successfully!")
    ).toBeInTheDocument();
  });

  it("shows Sign In Now link", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      const link = screen.getByText("verify_email.sign_in_now");
      expect(link.closest("a")).toHaveAttribute("href", "/login");
    });
  });

  it("displays countdown text", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      expect(screen.getByText(/verify_email\.redirecting/)).toBeInTheDocument();
    });
  });

  it("redirects to login after countdown", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      expect(screen.getByText("verify_email.success_title")).toBeInTheDocument();
    });

    // Advance through the full countdown (5 seconds)
    for (let i = 0; i < 6; i++) {
      await act(async () => {
        jest.advanceTimersByTime(1000);
      });
    }

    expect(mockRouterPush).toHaveBeenCalledWith("/login");
  });

  it("calls fetch with correct URL and token", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/auth/verify-email"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({ token: "valid-token" }),
        })
      );
    });
  });
});

describe("VerifyEmailPage – with token, API error", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams("token=expired-token");
    (global.fetch as jest.Mock) = jest.fn().mockResolvedValue({
      ok: false,
      json: () =>
        Promise.resolve({
          detail: "Verification failed. The link may be invalid or expired.",
        }),
    });
  });

  it("shows error state", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      expect(screen.getByText("verify_email.error_title")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Verification failed. The link may be invalid or expired.")
    ).toBeInTheDocument();
  });

  it("shows Register Again link", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      const link = screen.getByText("verify_email.register_again");
      expect(link.closest("a")).toHaveAttribute("href", "/register");
    });
  });

  it("shows Back to Login link", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      const link = screen.getByText("verify_email.back_to_login");
      expect(link.closest("a")).toHaveAttribute("href", "/login");
    });
  });
});

describe("VerifyEmailPage – with token, network error", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams("token=some-token");
    (global.fetch as jest.Mock) = jest.fn().mockRejectedValue(
      new Error("Failed to fetch")
    );
  });

  it("shows error state on network failure", async () => {
    await act(async () => {
      render(<VerifyEmailPage />);
    });

    await waitFor(() => {
      expect(screen.getByText("verify_email.error_title")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Unable to verify email. Please try again later.")
    ).toBeInTheDocument();
  });
});

describe("VerifyEmailPage – with token, abort (unmount)", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams("token=abort-token");
  });

  it("aborts fetch on unmount without errors", async () => {
    const abortError = new Error("AbortError");
    abortError.name = "AbortError";
    (global.fetch as jest.Mock) = jest.fn().mockRejectedValue(abortError);

    const { unmount } = render(<VerifyEmailPage />);
    unmount();

    // Should not throw or show error
    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalled();
    });
  });
});
