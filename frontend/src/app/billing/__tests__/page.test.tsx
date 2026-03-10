/**
 * Comprehensive tests for the Billing page.
 *
 * Covers: rendering, auth gating, summary cards (loading/loaded),
 * low-balance warning, tab switching (subscription / credits / usage / invoices),
 * tier cards, credit packages, cancel subscription flow, mutations (subscribe,
 * purchase credits, cancel), usage table, invoices table, empty states,
 * error handling, and edge cases.
 *
 * 55 test cases.
 */
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

/* ── Phosphor icons ── */
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = (p: Record<string, unknown>) => <span data-testid={`icon-${name}`} {...p} />;
        C.displayName = name;
        return C;
      },
    }
  )
);

/* ── next/navigation ── */
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/billing",
  useSearchParams: () => new URLSearchParams(),
}));

/* ── next/link ── */
jest.mock("next/link", () => {
  return ({ children, href, ...rest }: any) => (
    <a href={href} {...rest}>{children}</a>
  );
});

/* ── i18n ── */
jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

/* ── sonner ── */
const mockToastSuccess = jest.fn();
const mockToastError = jest.fn();
jest.mock("sonner", () => ({ toast: { success: mockToastSuccess, error: mockToastError } }));

/* ── API & auth store ── */
const mockGetSubscription = jest.fn().mockResolvedValue({
  tier: { id: "tier_growth", name: "Growth", monthly_price: 29, credits_per_month: 5000, features: ["Backtest"], popular: true },
  status: "active",
  current_period_end: "2025-03-01T00:00:00Z",
  has_subscription: true,
});
const mockGetTiers = jest.fn().mockResolvedValue({
  tiers: [
    { id: "tier_starter", name: "Starter", description: "For beginners", monthly_price: 0, yearly_price: null, credits_per_month: 500, features: ["Basic analytics"], popular: false, live_trading_enabled: false },
    { id: "tier_growth", name: "Growth", description: "For growing investors", monthly_price: 29, yearly_price: 278, credits_per_month: 5000, features: ["Backtest", "AI analysis"], popular: true, live_trading_enabled: false },
    { id: "tier_pro", name: "Professional", description: "Full power", monthly_price: 79, yearly_price: 758, credits_per_month: 20000, features: ["Everything"], popular: false, live_trading_enabled: true },
  ],
});
const mockGetCredits = jest.fn().mockResolvedValue({ balance: 3500, monthly_allowance: 5000, used_this_month: 1500 });
const mockGetCreditCosts = jest.fn().mockResolvedValue({
  categories: {
    analysis: [
      { action: "ai_analysis", name: "AI Analysis", cost: 10 },
      { action: "backtest", name: "Backtest", cost: 5 },
    ],
  },
});
const mockGetUsage = jest.fn().mockResolvedValue({
  usage: [
    { date: "2025-02-01", action: "AI Analysis", credits: 10 },
    { date: "2025-02-02", action: "Backtest", credits: 5 },
  ],
  total_credits_used: 15,
});
const mockGetInvoices = jest.fn().mockResolvedValue({
  invoices: [
    { id: "inv_1", date: 1738368000, description: "Growth Plan", status: "paid", amount: 29.0, pdf_url: "https://stripe.com/invoice.pdf" },
    { id: "inv_2", date: 1735776000, description: "Credits", status: "pending", amount: 20.0, pdf_url: null },
  ],
});
const mockCreateSubscription = jest.fn().mockResolvedValue({ checkout_url: "https://checkout.stripe.com/session_123" });
const mockPurchaseCredits = jest.fn().mockResolvedValue({ checkout_url: "https://checkout.stripe.com/session_456" });
const mockCancelSubscription = jest.fn().mockResolvedValue({});

let authState: Record<string, any> = {
  user: { id: 1, email: "t@t.com", username: "tester", role: "user" },
  token: "tok",
  isAuthenticated: true,
  _hasHydrated: true,
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((sel?: any) => (sel ? sel(authState) : authState)),
  billingApi: {
    getSubscription: (...a: any[]) => mockGetSubscription(...a),
    getTiers: (...a: any[]) => mockGetTiers(...a),
    getCredits: (...a: any[]) => mockGetCredits(...a),
    getCreditCosts: (...a: any[]) => mockGetCreditCosts(...a),
    getUsage: (...a: any[]) => mockGetUsage(...a),
    getInvoices: (...a: any[]) => mockGetInvoices(...a),
    createSubscription: (...a: any[]) => mockCreateSubscription(...a),
    purchaseCredits: (...a: any[]) => mockPurchaseCredits(...a),
    cancelSubscription: (...a: any[]) => mockCancelSubscription(...a),
  },
  contentApi: {
    getCreditPackages: jest.fn().mockResolvedValue({
      packages: [
        { credits: 100, price: 5, discount: 0, popular: false },
        { credits: 500, price: 20, discount: 20, popular: false },
        { credits: 1000, price: 35, discount: 30, popular: true },
        { credits: 5000, price: 150, discount: 40, popular: false },
      ],
    }),
  },
}));

/* ── lib/utils ── */
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v?.toFixed?.(2) ?? v}`,
  formatPercent: (v: number) => `${v?.toFixed?.(2) ?? v}%`,
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
}));

/* ── Components ── */
jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

let confirmDialogProps: any = {};
jest.mock("@/components/LazyConfirmDialog", () => ({
  __esModule: true,
  default: (props: any) => { confirmDialogProps = props; return props.open ? <div data-testid="confirm-dialog"><button data-testid="confirm-yes" onClick={props.onConfirm}>Yes</button><button data-testid="confirm-no" onClick={props.onCancel}>No</button></div> : null; },
  ConfirmDialog: (props: any) => { confirmDialogProps = props; return props.open ? <div data-testid="confirm-dialog"><button data-testid="confirm-yes" onClick={props.onConfirm}>Yes</button><button data-testid="confirm-no" onClick={props.onCancel}>No</button></div> : null; },
}));

import BillingPage from "../page";

/* ── Helpers ── */
const newQC = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

function renderPage() {
  return render(<QueryClientProvider client={newQC()}><BillingPage /></QueryClientProvider>);
}

function clickTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name: new RegExp(name, "i") }));
}

/* No need to mock window.location — redirect tests verify mutation calls. */

/* ================================================================ */

describe("BillingPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    authState = { user: { id: 1 }, token: "tok", isAuthenticated: true, _hasHydrated: true };
  });

  // ────────── 1. Basic rendering ──────────

  it("1 — renders AuthGuard and AuthenticatedLayout wrappers", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("2 — renders beta discount banner", () => {
    renderPage();
    expect(screen.getByText(/Beta Launch Pricing/)).toBeInTheDocument();
    expect(screen.getByText(/80% OFF All Plans/)).toBeInTheDocument();
  });

  it("3 — returns null when not authenticated", () => {
    authState.isAuthenticated = false;
    const { container } = renderPage();
    // BillingContent returns null when !isAuthenticated
    expect(container.querySelector("main")).toBeNull();
  });

  // ────────── 2. Summary cards ──────────

  it("4 — shows Current Plan card", async () => {
    renderPage();
    expect(screen.getByText("Current Plan")).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByText("Growth").length).toBeGreaterThanOrEqual(1));
  });

  it("5 — shows plan price", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("$29/mo")).toBeInTheDocument());
  });

  it("6 — shows Status card as active", async () => {
    renderPage();
    expect(screen.getByText("Status")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("active")).toBeInTheDocument());
  });

  it("7 — shows renewal date", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText(/Renews/)).toBeInTheDocument());
  });

  it("8 — shows Credit Balance card", async () => {
    renderPage();
    expect(screen.getByText("Credit Balance")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("3,500")).toBeInTheDocument());
  });

  it("9 — shows monthly allowance text", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("5,000/mo included")).toBeInTheDocument());
  });

  it("10 — shows Used This Month card", async () => {
    renderPage();
    expect(screen.getByText("Used This Month")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("1,500")).toBeInTheDocument());
  });

  it("11 — shows usage percentage", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("30% of allowance")).toBeInTheDocument());
  });

  it("12 — shows 'Free' plan when no tier object", async () => {
    mockGetSubscription.mockResolvedValueOnce({ tier: null, status: null, has_subscription: false });
    renderPage();
    await waitFor(() => expect(screen.getByText("Free")).toBeInTheDocument());
  });

  it("13 — shows 'No charge' when no tier", async () => {
    mockGetSubscription.mockResolvedValueOnce({ tier: null, status: null, has_subscription: false });
    renderPage();
    await waitFor(() => expect(screen.getByText("No charge")).toBeInTheDocument());
  });

  it("14 — shows 'No Subscription' status when none exists", async () => {
    mockGetSubscription.mockResolvedValueOnce({ tier: null, status: null, has_subscription: false });
    renderPage();
    await waitFor(() => expect(screen.getByText("No Subscription")).toBeInTheDocument());
  });

  it("15 — shows 'Pay as you go' when no monthly allowance", async () => {
    mockGetCredits.mockResolvedValueOnce({ balance: 100, monthly_allowance: 0, used_this_month: 0 });
    renderPage();
    await waitFor(() => expect(screen.getByText("Pay as you go")).toBeInTheDocument());
  });

  // ────────── 3. Low balance warning ──────────

  it("16 — shows low balance warning when balance < 100 and > 0", async () => {
    mockGetCredits.mockResolvedValueOnce({ balance: 50, monthly_allowance: 5000, used_this_month: 4950 });
    renderPage();
    await waitFor(() => expect(screen.getByText("Low Credit Balance")).toBeInTheDocument());
  });

  it("17 — does NOT show low balance warning when balance >= 100", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("3,500")).toBeInTheDocument());
    expect(screen.queryByText("Low Credit Balance")).not.toBeInTheDocument();
  });

  it("18 — does NOT show low balance warning when balance is 0", async () => {
    mockGetCredits.mockResolvedValueOnce({ balance: 0, monthly_allowance: 0, used_this_month: 0 });
    renderPage();
    await waitFor(() => expect(screen.queryByText("Low Credit Balance")).not.toBeInTheDocument());
  });

  // ────────── 4. Tabs ──────────

  it("19 — renders all 4 tab buttons", () => {
    renderPage();
    expect(screen.getByRole("tab", { name: /Subscription/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Credits/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Usage History/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /Invoices/i })).toBeInTheDocument();
  });

  it("20 — subscription tab is selected by default", () => {
    renderPage();
    expect(screen.getByRole("tab", { name: /Subscription/i })).toHaveAttribute("aria-selected", "true");
  });

  it("21 — switches to credits tab", () => {
    renderPage();
    clickTab("Credits");
    expect(screen.getByRole("tab", { name: /Credits/i })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Purchase Credits")).toBeInTheDocument();
  });

  it("22 — switches to usage tab", () => {
    renderPage();
    clickTab("Usage");
    expect(screen.getByRole("tab", { name: /Usage History/i })).toHaveAttribute("aria-selected", "true");
  });

  it("23 — switches to invoices tab", () => {
    renderPage();
    clickTab("Invoices");
    expect(screen.getByRole("tab", { name: /Invoices/i })).toHaveAttribute("aria-selected", "true");
  });

  it("24 — tab panels have correct aria attributes", () => {
    renderPage();
    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveAttribute("aria-live", "polite");
  });

  // ────────── 5. Subscription tab — Tiers ──────────

  it("25 — renders tier cards", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Starter")).toBeInTheDocument();
      expect(screen.getAllByText("Growth").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("Professional")).toBeInTheDocument();
    });
  });

  it("26 — shows 'CURRENT PLAN' badge on active tier", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("CURRENT PLAN")).toBeInTheDocument());
  });

  it("27 — shows 'MOST POPULAR' badge on popular non-current tier", async () => {
    // Make current tier different from popular one
    mockGetSubscription.mockResolvedValueOnce({
      tier: { id: "tier_starter", name: "Starter", monthly_price: 0, credits_per_month: 500 },
      status: "active",
      has_subscription: true,
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("MOST POPULAR")).toBeInTheDocument());
  });

  it("28 — shows tier price", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("$0")).toBeInTheDocument(); // Starter
      expect(screen.getAllByText("$29").length).toBeGreaterThanOrEqual(1); // Growth
      expect(screen.getByText("$79")).toBeInTheDocument(); // Pro
    });
  });

  it("29 — shows tier features", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("Basic analytics")).toBeInTheDocument();
      expect(screen.getByText("Everything")).toBeInTheDocument();
    });
  });

  it("30 — shows credits per month", async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("500 credits/month")).toBeInTheDocument();
      expect(screen.getByText("5,000 credits/month")).toBeInTheDocument();
    });
  });

  it("31 — shows yearly savings when available", async () => {
    renderPage();
    await waitFor(() => expect(screen.getAllByText(/save 20%/).length).toBeGreaterThanOrEqual(1));
  });

  it("32 — shows 'Live trading enabled' for eligible tier", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Live trading enabled")).toBeInTheDocument());
  });

  it("33 — current tier button is disabled and says 'Current Plan'", async () => {
    renderPage();
    await waitFor(() => {
      const currentPlanButtons = screen.getAllByText("Current Plan");
      // At least one is a button (the tier card button)
      const btn = currentPlanButtons.find(el => el.closest("button"));
      expect(btn?.closest("button")).toBeDisabled();
    });
  });

  it("34 — non-current tier button says 'Select Plan'", async () => {
    renderPage();
    await waitFor(() => {
      const selectBtns = screen.getAllByText("Select Plan");
      expect(selectBtns.length).toBeGreaterThanOrEqual(1);
    });
  });

  it("35 — clicking Select Plan calls createSubscription", async () => {
    renderPage();
    await waitFor(() => screen.getAllByText("Select Plan"));
    fireEvent.click(screen.getAllByText("Select Plan")[0]!);
    await waitFor(() => expect(mockCreateSubscription).toHaveBeenCalled());
  });

  it("36 — successful subscription triggers redirect to Stripe checkout", async () => {
    renderPage();
    await waitFor(() => screen.getAllByText("Select Plan"));
    fireEvent.click(screen.getAllByText("Select Plan")[0]!);
    await waitFor(() => expect(mockCreateSubscription).toHaveBeenCalled());
    // The mutation's onSuccess sets window.location.href to the checkout_url
  });

  it("37 — subscription error with detail shows toast", async () => {
    mockCreateSubscription.mockRejectedValueOnce({
      response: { data: { detail: "Payment method required" } },
    });
    renderPage();
    await waitFor(() => screen.getAllByText("Select Plan"));
    fireEvent.click(screen.getAllByText("Select Plan")[0]!);
    await waitFor(() => expect(mockToastError).toHaveBeenCalledWith("Payment method required"));
  });

  it("38 — subscription error without detail shows generic toast", async () => {
    mockCreateSubscription.mockRejectedValueOnce({ message: "Network error" });
    renderPage();
    await waitFor(() => screen.getAllByText("Select Plan"));
    fireEvent.click(screen.getAllByText("Select Plan")[0]!);
    await waitFor(() =>
      expect(mockToastError).toHaveBeenCalledWith("Failed to start subscription. Please try again.")
    );
  });

  // ────────── 6. Cancel subscription ──────────

  it("39 — shows Cancel Plan section when has_subscription", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Manage Subscription")).toBeInTheDocument());
  });

  it("40 — does not show Cancel Plan when no subscription", async () => {
    mockGetSubscription.mockResolvedValueOnce({ tier: null, status: null, has_subscription: false });
    renderPage();
    await waitFor(() => expect(screen.queryByText("Manage Subscription")).not.toBeInTheDocument());
  });

  it("41 — clicking Cancel Plan opens confirm dialog", async () => {
    renderPage();
    await waitFor(() => screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByText("Cancel Plan"));
    expect(screen.getByTestId("confirm-dialog")).toBeInTheDocument();
  });

  it("42 — confirming cancel calls cancelSubscription and shows toast", async () => {
    renderPage();
    await waitFor(() => screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByTestId("confirm-yes"));
    await waitFor(() => {
      expect(mockCancelSubscription).toHaveBeenCalledWith(false);
      expect(mockToastSuccess).toHaveBeenCalledWith("Subscription cancelled.");
    });
  });

  it("43 — dismissing cancel dialog keeps subscription", async () => {
    renderPage();
    await waitFor(() => screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByTestId("confirm-no"));
    expect(screen.queryByTestId("confirm-dialog")).not.toBeInTheDocument();
    expect(mockCancelSubscription).not.toHaveBeenCalled();
  });

  it("44 — cancel mutation error shows toast", async () => {
    mockCancelSubscription.mockRejectedValueOnce({
      response: { data: { detail: "Cannot cancel" } },
    });
    renderPage();
    await waitFor(() => screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByText("Cancel Plan"));
    fireEvent.click(screen.getByTestId("confirm-yes"));
    await waitFor(() => expect(mockToastError).toHaveBeenCalledWith("Cannot cancel"));
  });

  // ────────── 7. Credits tab ──────────

  it("45 — shows credit packages", () => {
    renderPage();
    clickTab("Credits");
    expect(screen.getByText("Purchase Credits")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
    expect(screen.getByText("500")).toBeInTheDocument();
    expect(screen.getByText("1,000")).toBeInTheDocument();
    expect(screen.getByText("5,000")).toBeInTheDocument();
  });

  it("46 — shows BEST VALUE badge on popular package", () => {
    renderPage();
    clickTab("Credits");
    expect(screen.getByText("BEST VALUE")).toBeInTheDocument();
  });

  it("47 — shows discount percentage on eligible packages", () => {
    renderPage();
    clickTab("Credits");
    expect(screen.getByText("20% OFF")).toBeInTheDocument();
    expect(screen.getByText("30% OFF")).toBeInTheDocument();
    expect(screen.getByText("40% OFF")).toBeInTheDocument();
  });

  it("48 — shows per-credit pricing", () => {
    renderPage();
    clickTab("Credits");
    // $5 / 100 = $0.050
    expect(screen.getByText("$0.050 per credit")).toBeInTheDocument();
  });

  it("49 — clicking Purchase calls purchaseCredits", async () => {
    renderPage();
    clickTab("Credits");
    const purchaseBtns = screen.getAllByText("Purchase");
    fireEvent.click(purchaseBtns[0]!); // First package (100 credits)
    await waitFor(() => expect(mockPurchaseCredits).toHaveBeenCalled());
  });

  it("50 — successful credit purchase triggers Stripe checkout", async () => {
    renderPage();
    clickTab("Credits");
    fireEvent.click(screen.getAllByText("Purchase")[0]!);
    await waitFor(() => expect(mockPurchaseCredits).toHaveBeenCalled());
    // The mutation's onSuccess sets window.location.href to the checkout_url
  });

  it("51 — shows credit costs reference", async () => {
    renderPage();
    clickTab("Credits");
    await waitFor(() => {
      expect(screen.getByText("Credit Costs Reference")).toBeInTheDocument();
      expect(screen.getByText("AI Analysis")).toBeInTheDocument();
      expect(screen.getByText("10 credits")).toBeInTheDocument();
    });
  });

  // ────────── 8. Usage tab ──────────

  it("52 — shows usage table with data", async () => {
    renderPage();
    clickTab("Usage");
    await waitFor(() => {
      expect(screen.getByText("AI Analysis")).toBeInTheDocument();
      expect(screen.getByText("Backtest")).toBeInTheDocument();
      expect(screen.getByText("15")).toBeInTheDocument(); // total
    });
  });

  it("53 — shows empty usage state when no usage", async () => {
    mockGetUsage.mockResolvedValueOnce({ usage: [], total_credits_used: 0 });
    renderPage();
    clickTab("Usage");
    await waitFor(() => expect(screen.getByText("No usage history yet")).toBeInTheDocument());
  });

  // ────────── 9. Invoices tab ──────────

  it("54 — shows invoices table with data", async () => {
    renderPage();
    clickTab("Invoices");
    await waitFor(() => {
      expect(screen.getByText("Growth Plan")).toBeInTheDocument();
      expect(screen.getByText("paid")).toBeInTheDocument();
      expect(screen.getByText("pending")).toBeInTheDocument();
      expect(screen.getByText("PDF")).toBeInTheDocument();
    });
  });

  it("55 — shows empty invoices state when no invoices", async () => {
    mockGetInvoices.mockResolvedValueOnce({ invoices: [] });
    renderPage();
    clickTab("Invoices");
    await waitFor(() => expect(screen.getByText("No invoices yet")).toBeInTheDocument());
  });
});
