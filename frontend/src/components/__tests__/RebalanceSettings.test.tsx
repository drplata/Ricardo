/**
 * Comprehensive tests for RebalanceSettings component.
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
    rebalancePrefs: jest.fn(),
    setRebalancePrefs: jest.fn(),
  },
}));

// Mock toast
jest.mock("sonner", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));

// Mock utils
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

import { RebalanceSettings } from "@/components/RebalanceSettings";

// ---- Helpers ----

function createWrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const defaultPrefs = {
  mode: "manual",
  frequency: "weekly",
  drift_threshold: 0.05,
  unsuitable_action: "ask",
  event_triggers: { news_signals: true, earnings: true, sentiment: true },
  max_trade_size: 10000,
  excluded_sectors: [],
  is_active: true,
  last_rebalance_at: null,
};

const prefsWithExclusions = {
  ...defaultPrefs,
  excluded_sectors: ["Energy", "Utilities"],
  last_rebalance_at: "2026-02-01T12:00:00Z",
};

beforeEach(() => {
  jest.clearAllMocks();
  (brokerApi.rebalancePrefs as jest.Mock).mockResolvedValue(defaultPrefs);
  (brokerApi.setRebalancePrefs as jest.Mock).mockResolvedValue({});
});

describe("RebalanceSettings", () => {
  // ── Header ──

  it("renders header with portfolio name", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="My Portfolio" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Rebalancing Settings")).toBeInTheDocument();
    expect(screen.getByText("My Portfolio")).toBeInTheDocument();
  });

  // ── Loading state ──

  it("shows loading skeleton while fetching prefs", () => {
    (brokerApi.rebalancePrefs as jest.Mock).mockReturnValue(new Promise(() => {}));
    const { container } = render(
      <RebalanceSettings portfolioId={1} portfolioName="P" />,
      { wrapper: createWrapper() },
    );
    expect(container.querySelector(".animate-pulse")).toBeTruthy();
  });

  // ── Active/Inactive toggle ──

  it("shows Active button when is_active is true", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Active")).toBeInTheDocument();
  });

  it("toggles to Inactive when kill switch is clicked", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Active"));
    expect(screen.getByText("Inactive")).toBeInTheDocument();
  });

  it("clicking kill switch also enters editing mode", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Active"));
    expect(screen.getByText("Save")).toBeInTheDocument();
    expect(screen.getByText("Cancel")).toBeInTheDocument();
  });

  // ── Edit / Cancel / Save ──

  it("shows Edit button initially", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Edit")).toBeInTheDocument();
  });

  it("shows Save and Cancel when Edit is clicked", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    expect(screen.getByText("Save")).toBeInTheDocument();
    expect(screen.getByText("Cancel")).toBeInTheDocument();
  });

  it("returns to Edit button when Cancel is clicked", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Cancel"));
    expect(screen.getByText("Edit")).toBeInTheDocument();
  });

  it("calls setRebalancePrefs on Save and shows success toast", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      mode: "manual",
      frequency: "weekly",
    })));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Rebalancing preferences saved"));
  });

  it("shows error toast on save failure", async () => {
    (brokerApi.setRebalancePrefs as jest.Mock).mockRejectedValue(new Error("fail"));
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to save preferences"));
  });

  // ── Mode selector ──

  it("renders all three mode options", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Rebalancing Mode")).toBeInTheDocument();
    expect(screen.getByText("Manual")).toBeInTheDocument();
    expect(screen.getByText("Semi-Auto")).toBeInTheDocument();
    expect(screen.getByText("Full-Auto")).toBeInTheDocument();
  });

  it("mode buttons are disabled when not editing", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Manual");
    const fullAutoBtn = screen.getByText("Full-Auto").closest("button");
    expect(fullAutoBtn).toBeDisabled();
  });

  it("can change mode to semi_auto when editing", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Semi-Auto"));
    // Click Save and verify the mode is sent
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      mode: "semi_auto",
    })));
  });

  // ── Full-auto warning dialog ──

  it("shows full-auto warning dialog when full_auto is selected", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    expect(screen.getByText("Enable Full-Auto Mode")).toBeInTheDocument();
    expect(screen.getByText(/execute trades on your behalf/)).toBeInTheDocument();
  });

  it("full-auto confirm button is disabled without acknowledgement", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    const confirmBtn = screen.getByText("Enable Full-Auto");
    expect(confirmBtn.closest("button")).toBeDisabled();
  });

  it("enables confirm button after checkbox is checked", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    const checkbox = screen.getByRole("checkbox");
    fireEvent.click(checkbox);
    const confirmBtn = screen.getByText("Enable Full-Auto");
    expect(confirmBtn.closest("button")).not.toBeDisabled();
  });

  it("confirms full-auto mode and closes dialog", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByText("Enable Full-Auto"));
    // Dialog should be closed
    expect(screen.queryByText("Enable Full-Auto Mode")).not.toBeInTheDocument();
    // Now save and verify full_auto mode
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      mode: "full_auto",
    })));
  });

  it("cancels full-auto dialog via Cancel button", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    // Click Cancel in the dialog
    const cancelButtons = screen.getAllByText("Cancel");
    fireEvent.click(cancelButtons[cancelButtons.length - 1]!);
    expect(screen.queryByText("Enable Full-Auto Mode")).not.toBeInTheDocument();
  });

  it("cancels full-auto dialog via backdrop click", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    // Click the backdrop overlay
    const backdrop = screen.getByText("Enable Full-Auto Mode").closest(".fixed");
    fireEvent.click(backdrop!);
    expect(screen.queryByText("Enable Full-Auto Mode")).not.toBeInTheDocument();
  });

  it("does not close dialog when clicking inside the dialog content", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    const dialogContent = screen.getByText("Enable Full-Auto Mode").closest(".bg-card");
    fireEvent.click(dialogContent!);
    expect(screen.getByText("Enable Full-Auto Mode")).toBeInTheDocument();
  });

  // ── Frequency selector ──

  it("renders frequency select with options", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    const select = await screen.findByDisplayValue("Weekly (Friday close)");
    expect(select).toBeInTheDocument();
  });

  it("can change frequency when editing", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    const select = screen.getByDisplayValue("Weekly (Friday close)");
    fireEvent.change(select, { target: { value: "daily" } });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      frequency: "daily",
    })));
  });

  // ── Unsuitable action selector ──

  it("renders unsuitable action select", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("When Position is Unsuitable")).toBeInTheDocument();
  });

  it("can change unsuitable action", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    const select = screen.getByDisplayValue("Ask me first");
    fireEvent.change(select, { target: { value: "auto_substitute" } });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      unsuitable_action: "auto_substitute",
    })));
  });

  // ── Drift threshold slider ──

  it("renders drift threshold with percentage display", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Drift Threshold")).toBeInTheDocument();
    expect(screen.getByText("5%")).toBeInTheDocument();
  });

  it("can change drift threshold via slider", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "10" } });
    // Both the slider label and the badge may show "10%"
    expect(screen.getAllByText(/10%/).length).toBeGreaterThanOrEqual(1);
  });

  // ── Max trade size ──

  it("renders max trade size input", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Max Single Trade Size")).toBeInTheDocument();
  });

  it("can clear max trade size for no limit", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    const input = screen.getByRole("spinbutton");
    fireEvent.change(input, { target: { value: "" } });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      max_trade_size: null,
    })));
  });

  // ── Event triggers ──

  it("renders event trigger buttons", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Event-Driven Triggers")).toBeInTheDocument();
    expect(screen.getByText("News Signals")).toBeInTheDocument();
    expect(screen.getByText("Earnings Surprises")).toBeInTheDocument();
    expect(screen.getByText("Sentiment Divergence")).toBeInTheDocument();
  });

  it("can toggle an event trigger off", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("News Signals"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      event_triggers: expect.objectContaining({ news_signals: false }),
    })));
  });

  // ── Sector exclusions ──

  it("renders all GICS sectors", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("Excluded Sectors")).toBeInTheDocument();
    expect(screen.getByText("Energy")).toBeInTheDocument();
    expect(screen.getByText("Financials")).toBeInTheDocument();
    expect(screen.getByText("Real Estate")).toBeInTheDocument();
  });

  it("can toggle a sector exclusion", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Energy"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      excluded_sectors: ["Energy"],
    })));
  });

  it("can remove a sector exclusion", async () => {
    (brokerApi.rebalancePrefs as jest.Mock).mockResolvedValue(prefsWithExclusions);
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("(2 excluded)")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Edit"));
    // Click on "✕ Energy" to remove it
    fireEvent.click(screen.getByText("✕ Energy"));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(brokerApi.setRebalancePrefs).toHaveBeenCalledWith(1, expect.objectContaining({
      excluded_sectors: ["Utilities"],
    })));
  });

  it("shows excluded count badge", async () => {
    (brokerApi.rebalancePrefs as jest.Mock).mockResolvedValue(prefsWithExclusions);
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText("(2 excluded)")).toBeInTheDocument();
  });

  // ── Last rebalance info ──

  it("shows last rebalance timestamp when present", async () => {
    (brokerApi.rebalancePrefs as jest.Mock).mockResolvedValue(prefsWithExclusions);
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    expect(await screen.findByText(/Last rebalance:/)).toBeInTheDocument();
  });

  it("does not show last rebalance when null", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    await screen.findByText("Rebalancing Settings");
    expect(screen.queryByText(/Last rebalance:/)).not.toBeInTheDocument();
  });

  // ── Safeguards list in dialog ──

  it("lists safeguards in full-auto warning dialog", async () => {
    render(<RebalanceSettings portfolioId={1} portfolioName="P" />, { wrapper: createWrapper() });
    fireEvent.click(await screen.findByText("Edit"));
    fireEvent.click(screen.getByText("Full-Auto"));
    expect(screen.getByText(/Max trade size limit/)).toBeInTheDocument();
    expect(screen.getByText(/Kill switch/)).toBeInTheDocument();
    expect(screen.getByText(/Full audit trail/)).toBeInTheDocument();
  });
});
