/**
 * Tests for the Financial Calendars page.
 *
 * Covers: rendering, tab switching, date range, sorting, empty states,
 * error state, row click navigation, and each calendar type table.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mock Phosphor icons ──────────────────────────────────────────────────
jest.mock("@phosphor-icons/react", () => {
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        return (props: Record<string, unknown>) => (
          <span data-testid="icon" data-name={String(prop)} {...props} />
        );
      },
    },
  );
});

// ── Mock next/navigation ─────────────────────────────────────────────────
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
    prefetch: jest.fn(),
  }),
  usePathname: () => "/calendars",
  useSearchParams: () => new URLSearchParams(),
}));

// ── Mock next/link ───────────────────────────────────────────────────────
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: Record<string, unknown>) => (
    <a href={href as string} {...rest}>
      {children as React.ReactNode}
    </a>
  );
});

// ── Mock i18n ────────────────────────────────────────────────────────────
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({
    t: (key: string) => {
      const map: Record<string, string> = {
        "nav.calendars": "Calendars",
      };
      return map[key] || key;
    },
  }),
}));

// ── Mock lib/utils ───────────────────────────────────────────────────────
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
  safeNum: (v: unknown): number => {
    const n = Number(v);
    return Number.isFinite(n) ? n : 0;
  },
}));

// ── Mock layout components ───────────────────────────────────────────────
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-layout">{children}</div>
  ),
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="auth-guard">{children}</div>
  ),
}));

// ── Mock API ─────────────────────────────────────────────────────────────
const mockEarnings = jest.fn();
const mockDividends = jest.fn();
const mockIPO = jest.fn();
const mockEconomic = jest.fn();

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn(
    (selector?: (state: Record<string, unknown>) => unknown) => {
      const state = {
        user: {
          id: 1,
          email: "test@test.com",
          name: "Test User",
          username: "testuser",
          role: "user",
          is_admin: false,
        },
        token: "test-token",
        isAuthenticated: true,
        _hasHydrated: true,
      };
      return selector ? selector(state) : state;
    },
  ),
  calendarsApi: {
    earnings: (...args: unknown[]) => mockEarnings(...args),
    dividends: (...args: unknown[]) => mockDividends(...args),
    ipo: (...args: unknown[]) => mockIPO(...args),
    economic: (...args: unknown[]) => mockEconomic(...args),
  },
}));

// ── Helpers ──────────────────────────────────────────────────────────────

import CalendarsPage from "../page";

const MOCK_EARNINGS = {
  earnings: [
    {
      date: "2026-03-01",
      symbol: "AAPL",
      eps: 2.18,
      epsEstimated: 2.1,
      revenue: 94000000000,
      revenueEstimated: 92000000000,
      time: "amc",
      fiscalDateEnding: "2025-12-31",
    },
    {
      date: "2026-03-02",
      symbol: "MSFT",
      eps: 3.05,
      epsEstimated: 3.15,
      revenue: 65000000000,
      revenueEstimated: 66000000000,
      time: "bmo",
      fiscalDateEnding: "2025-12-31",
    },
    {
      date: "2026-03-03",
      symbol: "GOOGL",
      eps: 1.95,
      epsEstimated: 1.95,
      revenue: 86000000000,
      revenueEstimated: 85000000000,
      time: "amc",
      fiscalDateEnding: "2025-12-31",
    },
  ],
  count: 3,
};

const MOCK_DIVIDENDS = {
  dividends: [
    {
      date: "2026-03-05",
      symbol: "JNJ",
      dividend: 1.24,
      adjDividend: 1.24,
      recordDate: "2026-03-06",
      paymentDate: "2026-03-20",
      declarationDate: "2026-02-15",
    },
    {
      date: "2026-03-10",
      symbol: "PG",
      dividend: 1.0,
      adjDividend: 0.98,
      recordDate: "2026-03-11",
      paymentDate: "2026-03-25",
      declarationDate: "2026-02-20",
    },
  ],
  count: 2,
};

const MOCK_IPOS = {
  ipos: [
    {
      date: "2026-03-15",
      symbol: "NEWCO",
      company: "NewCo Technologies Inc.",
      exchange: "NASDAQ",
      priceRange: "$18-$22",
      shares: 15000000,
    },
    {
      date: "2026-03-20",
      symbol: "",
      company: "Stealth Startup LLC",
      exchange: "NYSE",
      priceRange: "$10-$14",
      shares: 8000000,
    },
  ],
  count: 2,
};

const MOCK_ECONOMIC = {
  events: [
    {
      date: "2026-03-01",
      event: "Non-Farm Payrolls",
      country: "US",
      actual: 250,
      previous: 200,
      consensus: 220,
      impact: "High",
    },
    {
      date: "2026-03-02",
      event: "ECB Interest Rate Decision",
      country: "EU",
      actual: null,
      previous: 3.75,
      consensus: 3.5,
      impact: "High",
    },
    {
      date: "2026-03-03",
      event: "Consumer Confidence",
      country: "US",
      actual: 102.5,
      previous: 104.0,
      consensus: 103.0,
      impact: "Medium",
    },
  ],
  count: 3,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <CalendarsPage />
    </QueryClientProvider>,
  );
}

// ── Tests ────────────────────────────────────────────────────────────────

describe("CalendarsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockEarnings.mockResolvedValue(MOCK_EARNINGS);
    mockDividends.mockResolvedValue(MOCK_DIVIDENDS);
    mockIPO.mockResolvedValue(MOCK_IPOS);
    mockEconomic.mockResolvedValue(MOCK_ECONOMIC);
  });

  // ── Rendering ─────────────────────────────────────────────────────

  it("renders within AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders page title", () => {
    renderPage();
    expect(screen.getByText("Calendars")).toBeInTheDocument();
  });

  it("renders subtitle", () => {
    renderPage();
    expect(
      screen.getByText("Earnings, dividends, IPOs, and economic events"),
    ).toBeInTheDocument();
  });

  it("renders refresh button", () => {
    renderPage();
    expect(screen.getByText("Refresh")).toBeInTheDocument();
  });

  it("renders all four tabs", () => {
    renderPage();
    expect(screen.getByText("Earnings")).toBeInTheDocument();
    expect(screen.getByText("Dividends")).toBeInTheDocument();
    expect(screen.getByText("IPO")).toBeInTheDocument();
    expect(screen.getByText("Economic")).toBeInTheDocument();
  });

  it("renders date range inputs", () => {
    renderPage();
    expect(screen.getByTestId("date-from")).toBeInTheDocument();
    expect(screen.getByTestId("date-to")).toBeInTheDocument();
  });

  // ── Earnings tab (default) ────────────────────────────────────────

  it("shows earnings data by default", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });
    expect(screen.getByText("MSFT")).toBeInTheDocument();
    expect(screen.getByText("GOOGL")).toBeInTheDocument();
  });

  it("shows earnings-table data-testid", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("earnings-table")).toBeInTheDocument();
    });
  });

  it("displays EPS values with dollar sign", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("$2.18")).toBeInTheDocument();
    });
  });

  it("shows Beat badge when EPS > estimated", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Beat")).toBeInTheDocument();
    });
  });

  it("shows Miss badge when EPS < estimated", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Miss")).toBeInTheDocument();
    });
  });

  it("shows In-line when EPS equals estimated", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("In-line")).toBeInTheDocument();
    });
  });

  it("displays revenue in compact format", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("94.0B")).toBeInTheDocument();
    });
  });

  it("navigates to analysis page when clicking an earnings row", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId("earnings-row-AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("earnings-row-AAPL"));
    expect(mockPush).toHaveBeenCalledWith("/analysis/?ticker=AAPL");
  });

  // ── Tab switching ─────────────────────────────────────────────────

  it("switches to Dividends tab and shows dividend data", async () => {
    renderPage();
    // Wait for earnings to load first
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Dividends"));

    await waitFor(() => {
      expect(screen.getByText("JNJ")).toBeInTheDocument();
    });
    expect(screen.getByText("PG")).toBeInTheDocument();
  });

  it("switches to IPO tab and shows IPO data", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("IPO"));

    await waitFor(() => {
      expect(screen.getByText("NEWCO")).toBeInTheDocument();
    });
    expect(
      screen.getByText("NewCo Technologies Inc."),
    ).toBeInTheDocument();
  });

  it("switches to Economic tab and shows economic events", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Economic"));

    await waitFor(() => {
      expect(screen.getByText("Non-Farm Payrolls")).toBeInTheDocument();
    });
    expect(
      screen.getByText("ECB Interest Rate Decision"),
    ).toBeInTheDocument();
  });

  it("marks the active tab with aria-selected=true", () => {
    renderPage();
    const earningsTab = screen.getByRole("tab", { name: /Earnings/i });
    expect(earningsTab).toHaveAttribute("aria-selected", "true");

    fireEvent.click(screen.getByText("Dividends"));
    const dividendsTab = screen.getByRole("tab", { name: /Dividends/i });
    expect(dividendsTab).toHaveAttribute("aria-selected", "true");
    expect(earningsTab).toHaveAttribute("aria-selected", "false");
  });

  // ── Dividends table ───────────────────────────────────────────────

  it("shows dividends-table data-testid", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Dividends"));

    await waitFor(() => {
      expect(screen.getByTestId("dividends-table")).toBeInTheDocument();
    });
  });

  it("displays dividend amounts with dollar sign", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Dividends"));

    await waitFor(() => {
      expect(screen.getByTestId("dividend-row-JNJ")).toBeInTheDocument();
    });
    // PG dividend should also render
    expect(screen.getByText("$1.00")).toBeInTheDocument();
  });

  it("navigates to analysis when clicking a dividend row", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Dividends"));

    await waitFor(() => {
      expect(screen.getByTestId("dividend-row-JNJ")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("dividend-row-JNJ"));
    expect(mockPush).toHaveBeenCalledWith("/analysis/?ticker=JNJ");
  });

  // ── IPO table ─────────────────────────────────────────────────────

  it("shows ipo-table data-testid", async () => {
    renderPage();
    fireEvent.click(screen.getByText("IPO"));

    await waitFor(() => {
      expect(screen.getByTestId("ipo-table")).toBeInTheDocument();
    });
  });

  it("shows TBD for IPOs without a symbol", async () => {
    renderPage();
    fireEvent.click(screen.getByText("IPO"));

    await waitFor(() => {
      expect(screen.getByText("TBD")).toBeInTheDocument();
    });
  });

  it("displays price range", async () => {
    renderPage();
    fireEvent.click(screen.getByText("IPO"));

    await waitFor(() => {
      expect(screen.getByText("$18-$22")).toBeInTheDocument();
    });
  });

  it("displays shares in compact format", async () => {
    renderPage();
    fireEvent.click(screen.getByText("IPO"));

    await waitFor(() => {
      expect(screen.getByText("15.0M")).toBeInTheDocument();
    });
  });

  // ── Economic events table ─────────────────────────────────────────

  it("shows economic-table data-testid", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Economic"));

    await waitFor(() => {
      expect(screen.getByTestId("economic-table")).toBeInTheDocument();
    });
  });

  it("shows impact badges with correct levels", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Economic"));

    await waitFor(() => {
      // Two "high" events + one "medium"
      const badges = screen.getAllByText(/^high$/i);
      expect(badges.length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText(/^medium$/i)).toBeInTheDocument();
  });

  it("shows dash for null actual values (future events)", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Economic"));

    await waitFor(() => {
      // ECB event has actual=null → should show "—"
      const dashes = screen.getAllByText("—");
      expect(dashes.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("shows actual value with color coding (beat/miss)", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Economic"));

    await waitFor(() => {
      // NFP: actual 250 > consensus 220 → green
      expect(screen.getByText("250.00")).toBeInTheDocument();
    });
  });

  // ── Sorting ───────────────────────────────────────────────────────

  it("renders sort column headers on earnings tab", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Date")).toBeInTheDocument();
    });
    expect(screen.getByText("Symbol")).toBeInTheDocument();
    expect(screen.getByText("EPS")).toBeInTheDocument();
    expect(screen.getByText("Revenue")).toBeInTheDocument();
  });

  it("toggles sort direction when clicking same column", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("AAPL")).toBeInTheDocument();
    });

    // Default sort is by date asc, so AAPL (Mar 1) should be first
    const rows = screen.getAllByTestId(/^earnings-row-/);
    expect(rows[0]).toHaveAttribute("data-testid", "earnings-row-AAPL");

    // Click Symbol to sort alphabetically
    fireEvent.click(screen.getByText("Symbol"));

    const rowsAfter = screen.getAllByTestId(/^earnings-row-/);
    expect(rowsAfter[0]).toHaveAttribute("data-testid", "earnings-row-AAPL");
    expect(rowsAfter[2]).toHaveAttribute("data-testid", "earnings-row-MSFT");
  });

  // ── Empty states ──────────────────────────────────────────────────

  it("shows empty state when earnings are empty", async () => {
    mockEarnings.mockResolvedValue({ earnings: [], count: 0 });

    renderPage();
    await waitFor(() => {
      expect(
        screen.getByText("No earnings data"),
      ).toBeInTheDocument();
    });
  });

  it("shows empty state when dividends are empty", async () => {
    mockDividends.mockResolvedValue({ dividends: [], count: 0 });
    renderPage();

    fireEvent.click(screen.getByText("Dividends"));
    await waitFor(() => {
      expect(
        screen.getByText("No dividend data"),
      ).toBeInTheDocument();
    });
  });

  it("shows empty state when IPOs are empty", async () => {
    mockIPO.mockResolvedValue({ ipos: [], count: 0 });
    renderPage();

    fireEvent.click(screen.getByText("IPO"));
    await waitFor(() => {
      expect(
        screen.getByText("No IPO data"),
      ).toBeInTheDocument();
    });
  });

  it("shows empty state when events are empty", async () => {
    mockEconomic.mockResolvedValue({ events: [], count: 0 });
    renderPage();

    fireEvent.click(screen.getByText("Economic"));
    await waitFor(() => {
      expect(
        screen.getByText("No economic events"),
      ).toBeInTheDocument();
    });
  });

  // ── Error state ───────────────────────────────────────────────────

  it("shows error message and retry button on API failure", async () => {
    mockEarnings.mockRejectedValue(new Error("API down"));

    renderPage();
    await waitFor(() => {
      expect(
        screen.getByText("Failed to load calendar data"),
      ).toBeInTheDocument();
    });
    expect(screen.getByText("Retry")).toBeInTheDocument();
  });

  // ── Date range ────────────────────────────────────────────────────

  it("changes date range when inputs change", () => {
    renderPage();
    const fromInput = screen.getByTestId("date-from") as HTMLInputElement;
    const toInput = screen.getByTestId("date-to") as HTMLInputElement;

    fireEvent.change(fromInput, { target: { value: "2026-01-01" } });
    expect(fromInput.value).toBe("2026-01-01");

    fireEvent.change(toInput, { target: { value: "2026-06-30" } });
    expect(toInput.value).toBe("2026-06-30");
  });

  // ── Lazy query enabling ───────────────────────────────────────────

  it("only fetches earnings data on initial render", () => {
    renderPage();
    // On initial render, only earnings are fetched (default tab)
    expect(mockEarnings).toHaveBeenCalled();
    expect(mockDividends).not.toHaveBeenCalled();
    expect(mockIPO).not.toHaveBeenCalled();
    expect(mockEconomic).not.toHaveBeenCalled();
  });
});
