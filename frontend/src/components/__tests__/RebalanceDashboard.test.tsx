/**
 * Comprehensive tests for RebalanceDashboard component.
 */
import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { brokerApi } from "@/lib/api";
import { toast } from "sonner";

// Mock phosphor icons
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = ({ children, ...rest }: Record<string, unknown>) => (
          <span data-testid={`icon-${name}`} {...rest}>
            {children as React.ReactNode}
          </span>
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

// Mock API
jest.mock("@/lib/api", () => ({
  brokerApi: {
    rebalanceAnalysis: jest.fn(),
    rebalanceHistory: jest.fn(),
    rebalanceExecute: jest.fn(),
    rebalanceApprove: jest.fn(),
    rebalanceReject: jest.fn(),
  },
}));

// Mock toast
jest.mock("sonner", () => ({
  toast: { success: jest.fn(), error: jest.fn(), info: jest.fn() },
}));

// Mock utils
jest.mock("@/lib/utils", () => ({
  formatCurrency: (v: number) => `$${v.toFixed(2)}`,
  formatPercent: (v: number) => `${(v * 100).toFixed(1)}%`,
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

import { RebalanceDashboard } from "@/components/RebalanceDashboard";

// ---- Helpers ----

function createWrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const analysisWithActions = {
  needs_rebalance: true,
  max_drift: 0.08,
  actions: [
    {
      id: 1, status: "planned", action_type: "resize",
      old_ticker: "AAPL", old_weight: 0.3, new_weight: 0.25,
      drift_amount: 0.05, trade_value: 500, shares_traded: 3,
    },
    {
      id: 2, status: "planned", action_type: "add_position",
      new_ticker: "MSFT", old_weight: 0, new_weight: 0.1,
      drift_amount: -0.1, trade_value: 1000, shares_traded: 5,
    },
    {
      id: 3, status: "executed", action_type: "close_to_cash",
      old_ticker: "TSLA", old_weight: 0.1, new_weight: 0,
      drift_amount: 0.1, trade_value: 800, shares_traded: 2,
    },
  ],
  total_trade_value: 2300,
};

const analysisBalanced = {
  needs_rebalance: false, max_drift: 0.02, actions: [], total_trade_value: 0,
};

const analysisNoMaxDrift = {
  needs_rebalance: false, max_drift: 0, actions: [], total_trade_value: 0,
};

const historyWithActions = {
  actions: [
    {
      id: 10, status: "executed", action_type: "resize",
      old_ticker: "GOOG", new_ticker: "GOOG",
      trigger_type: "scheduled", mode_used: "semi_auto",
      drift_amount: 0.04, trade_value: 250,
      created_at: "2026-01-15T10:00:00Z", reason: "Quarterly rebalance",
    },
    {
      id: 11, status: "failed", action_type: "substitute",
      old_ticker: "META", new_ticker: "NFLX",
      trigger_type: "event", mode_used: "full_auto",
      drift_amount: -0.03, trade_value: 300,
      created_at: "2026-01-10T09:00:00Z", reason: null,
    },
  ],
  count: 2,
};

const historyWithPendingApprovals = {
  actions: [
    {
      id: 20, status: "pending_approval", action_type: "resize",
      old_ticker: "AAPL", new_ticker: "AAPL",
      drift_amount: 0.06, trade_value: 600,
    },
    {
      id: 21, status: "pending_approval", action_type: "close_to_cash",
      old_ticker: "TSLA", drift_amount: -0.04, trade_value: null,
    },
  ],
  count: 2,
};

const emptyHistory = { actions: [], count: 0 };

beforeEach(() => {
  jest.clearAllMocks();
  (brokerApi.rebalanceAnalysis as jest.Mock).mockResolvedValue(analysisWithActions);
  (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(emptyHistory);
  (brokerApi.rebalanceExecute as jest.Mock).mockResolvedValue({ executed: 1, saved: 0, halted: false });
  (brokerApi.rebalanceApprove as jest.Mock).mockResolvedValue({});
  (brokerApi.rebalanceReject as jest.Mock).mockResolvedValue({});
});

describe("RebalanceDashboard", () => {
  // ── Header & static content ──

  it("renders the dashboard header with portfolio name", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="Growth" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Rebalancing Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Growth")).toBeInTheDocument();
  });

  it("renders Refresh Analysis and Run Rebalance buttons", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Refresh Analysis")).toBeInTheDocument();
    expect(screen.getByText("Run Rebalance")).toBeInTheDocument();
  });

  // ── Quick stat cards ──

  it("shows quick stat labels", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    for (const label of ["Max Drift", "Needs Rebalance", "Proposed Actions", "Pending Approvals"]) {
      expect(await screen.findByText(label)).toBeInTheDocument();
    }
  });

  it("displays max drift value", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("8.0%")).toBeInTheDocument();
  });

  it("displays 'Yes' when needs_rebalance is true", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Yes")).toBeInTheDocument();
  });

  it("displays 'No' when needs_rebalance is false", async () => {
    (brokerApi.rebalanceAnalysis as jest.Mock).mockResolvedValue(analysisBalanced);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("No")).toBeInTheDocument();
  });

  it("shows proposed actions count", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("3")).toBeInTheDocument();
  });

  it("shows pending approvals = 0 when none", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("0")).toBeInTheDocument();
  });

  // ── Loading states ──

  it("shows '—' placeholders while loading", () => {
    (brokerApi.rebalanceAnalysis as jest.Mock).mockReturnValue(new Promise(() => {}));
    (brokerApi.rebalanceHistory as jest.Mock).mockReturnValue(new Promise(() => {}));
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(3);
  });

  it("shows 'Analyzing portfolio drift...' in loading state", () => {
    (brokerApi.rebalanceAnalysis as jest.Mock).mockReturnValue(new Promise(() => {}));
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(screen.getByText("Analyzing portfolio drift...")).toBeInTheDocument();
  });

  // ── Tabs ──

  it("renders Drift Analysis and History tabs", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Drift Analysis")).toBeInTheDocument();
    expect(screen.getByText("History")).toBeInTheDocument();
  });

  it("defaults to drift tab showing the action table", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("AAPL")).toBeInTheDocument();
    expect(screen.getByText("Resize Position")).toBeInTheDocument();
  });

  it("switches to History tab showing empty state", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Rebalancing Dashboard");
    fireEvent.click(screen.getByText("History"));
    expect(await screen.findByText("No rebalancing history")).toBeInTheDocument();
    expect(screen.getByText(/Run a rebalance analysis/)).toBeInTheDocument();
  });

  it("switches to History tab showing history data", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithActions);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Rebalancing Dashboard");
    fireEvent.click(screen.getByText("History"));
    expect(await screen.findByText("GOOG")).toBeInTheDocument();
    expect(screen.getByText("Quarterly rebalance")).toBeInTheDocument();
  });

  it("shows 'Loading history...' when history is loading", () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockReturnValue(new Promise(() => {}));
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("History"));
    expect(screen.getByText("Loading history...")).toBeInTheDocument();
  });

  // ── Drift analysis table content ──

  it("renders action type labels & badges", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Resize Position")).toBeInTheDocument();
    expect(screen.getByText("Add Position")).toBeInTheDocument();
    expect(screen.getByText("Close to Cash")).toBeInTheDocument();
  });

  it("renders drift percentages with sign", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("+5.00%")).toBeInTheDocument();
    expect(screen.getByText("-10.00%")).toBeInTheDocument();
  });

  it("renders trade value using formatCurrency", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("$500.00")).toBeInTheDocument();
  });

  it("renders shares_traded values", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("3.00")).toBeInTheDocument();
  });

  it("renders status badges", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect((await screen.findAllByText("Planned")).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Executed")).toBeInTheDocument();
  });

  it("shows total trade value footer", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText(/3 actions/)).toBeInTheDocument();
    expect(screen.getByText(/\$2300\.00/)).toBeInTheDocument();
  });

  // ── Balanced portfolio ──

  it("shows 'Portfolio is balanced' with drift info", async () => {
    (brokerApi.rebalanceAnalysis as jest.Mock).mockResolvedValue(analysisBalanced);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Portfolio is balanced")).toBeInTheDocument();
    expect(screen.getByText(/within threshold/)).toBeInTheDocument();
  });

  it("shows fallback when max_drift is 0", async () => {
    (brokerApi.rebalanceAnalysis as jest.Mock).mockResolvedValue(analysisNoMaxDrift);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Portfolio is balanced")).toBeInTheDocument();
    expect(screen.getByText(/No active rebalancing/)).toBeInTheDocument();
  });

  // ── Execute rebalance ──

  it("disables Run Rebalance when needs_rebalance is false", async () => {
    (brokerApi.rebalanceAnalysis as jest.Mock).mockResolvedValue(analysisBalanced);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect((await screen.findByText("Run Rebalance")).closest("button")).toBeDisabled();
  });

  it("calls rebalanceExecute and shows success toast", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    // Wait for analysis to load so button is enabled
    await screen.findByText("Yes");
    fireEvent.click(screen.getByText("Run Rebalance"));
    await waitFor(() => expect(brokerApi.rebalanceExecute).toHaveBeenCalledWith(1));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith(expect.stringContaining("Rebalance complete")));
  });

  it("shows halted error toast", async () => {
    (brokerApi.rebalanceExecute as jest.Mock).mockResolvedValue({ halted: true, reason: "Kill switch" });
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Yes");
    fireEvent.click(screen.getByText("Run Rebalance"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Kill switch"));
  });

  it("shows halted fallback when reason is empty", async () => {
    (brokerApi.rebalanceExecute as jest.Mock).mockResolvedValue({ halted: true });
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Yes");
    fireEvent.click(screen.getByText("Run Rebalance"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Rebalancing halted — kill switch is active"));
  });

  it("shows info toast when actions_total is 0", async () => {
    (brokerApi.rebalanceExecute as jest.Mock).mockResolvedValue({ halted: false, actions_total: 0 });
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Yes");
    fireEvent.click(screen.getByText("Run Rebalance"));
    await waitFor(() => expect(toast.info).toHaveBeenCalled());
  });

  it("shows error toast on execute failure with detail", async () => {
    (brokerApi.rebalanceExecute as jest.Mock).mockRejectedValue({ response: { data: { detail: "Server error" } } });
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Yes");
    fireEvent.click(screen.getByText("Run Rebalance"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Server error"));
  });

  it("shows fallback error on execute failure without detail", async () => {
    (brokerApi.rebalanceExecute as jest.Mock).mockRejectedValue({});
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Yes");
    fireEvent.click(screen.getByText("Run Rebalance"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Rebalance failed"));
  });

  // ── Pending approvals banner ──

  it("shows pending approvals banner with 2 actions", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithPendingApprovals);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText(/2 actions awaiting approval/)).toBeInTheDocument();
    expect(screen.getAllByText("Approve")).toHaveLength(2);
    expect(screen.getAllByText("Reject")).toHaveLength(2);
  });

  it("shows singular when 1 pending approval", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue({
      actions: [historyWithPendingApprovals.actions[0]], count: 1,
    });
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText(/1 action awaiting approval/)).toBeInTheDocument();
  });

  it("calls rebalanceApprove on Approve click", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithPendingApprovals);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click((await screen.findAllByText("Approve"))[0]!);
    await waitFor(() => expect(brokerApi.rebalanceApprove).toHaveBeenCalledWith(20));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Action approved"));
  });

  it("calls rebalanceReject on Reject click", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithPendingApprovals);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click((await screen.findAllByText("Reject"))[0]!);
    await waitFor(() => expect(brokerApi.rebalanceReject).toHaveBeenCalledWith(20));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Action rejected"));
  });

  it("shows error toast when approve fails", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithPendingApprovals);
    (brokerApi.rebalanceApprove as jest.Mock).mockRejectedValue({ response: { data: { detail: "Approve error" } } });
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click((await screen.findAllByText("Approve"))[0]!);
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Approve error"));
  });

  it("shows fallback error when reject fails without detail", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithPendingApprovals);
    (brokerApi.rebalanceReject as jest.Mock).mockRejectedValue({});
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click((await screen.findAllByText("Reject"))[0]!);
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to reject"));
  });

  it("displays drift and trade_value in pending items", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithPendingApprovals);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("+6.00%")).toBeInTheDocument();
    expect(screen.getByText("≈ $600.00")).toBeInTheDocument();
  });

  // ── History tab details ──

  it("shows substitute with arrow in history", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithActions);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("History"));
    // Substitute renders old_ticker ArrowRight new_ticker as children of a span
    expect(await screen.findByText(/META/)).toBeInTheDocument();
    expect(screen.getByText(/NFLX/)).toBeInTheDocument();
  });

  it("renders history status badges", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithActions);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("History"));
    expect(await screen.findByText("Executed")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });

  it("shows count footer in history", async () => {
    (brokerApi.rebalanceHistory as jest.Mock).mockResolvedValue(historyWithActions);
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("History"));
    expect(await screen.findByText(/Showing 2/)).toBeInTheDocument();
  });

  it("does not show pending approvals banner when there are none", async () => {
    render(<RebalanceDashboard portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Rebalancing Dashboard");
    expect(screen.queryByText(/awaiting approval/)).not.toBeInTheDocument();
  });
});
