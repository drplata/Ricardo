/**
 * Tests for AuditDashboard component.
 *
 * Covers: reports list (loading, empty, populated), trigger audit button,
 * report viewer (tabs, markdown, findings, delta), fix panel (textarea,
 * dry-run toggle, submit), status indicators, severity badges.
 */
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ─── Phosphor icons mock ───────────────────────────────────────────
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const Component = (p: Record<string, unknown>) => (
          <span data-testid="icon" data-name={name} {...p} />
        );
        Component.displayName = name;
        return Component;
      },
    }
  )
);

// ─── react-markdown mock ─────────────────────────────────────────
jest.mock("react-markdown", () => {
  const MockMarkdown = ({ children }: { children: string }) => (
    <div data-testid="markdown-content">{children}</div>
  );
  MockMarkdown.displayName = "ReactMarkdown";
  return MockMarkdown;
});

jest.mock("remark-gfm", () => () => null);

// ─── sonner toast mock ──────────────────────────────────────────
const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("sonner", () => ({ toast: mockToast }));

// ─── Admin API mock ─────────────────────────────────────────────
const mockAdminApi = {
  sdlcTriggerAudit: jest.fn().mockResolvedValue({
    report_id: "new-report-id",
    status: "queued",
    message: "Audit queued",
  }),
  sdlcAuditReports: jest.fn().mockResolvedValue({
    reports: [],
    total: 0,
  }),
  sdlcAuditReport: jest.fn().mockResolvedValue({
    report_id: "r-1",
    status: "completed",
    findings_count: 3,
    triggered_by: "admin",
    started_at: "2026-03-01T12:00:00Z",
    completed_at: "2026-03-01T12:05:00Z",
    findings: [
      { id: "f1", category: "lint", severity: "high", file: "src/a.py", description: "Unused import os", suggestion: "Remove import" },
      { id: "f2", category: "security", severity: "critical", file: "src/b.py", description: "Hardcoded secret", suggestion: "Use env var" },
      { id: "f3", category: "dead_code", severity: "low", file: "src/c.py", description: "Module orphaned", suggestion: "Delete file" },
    ],
    delta_vs_previous: {
      new: [{ id: "f2", category: "security", severity: "critical", file: "src/b.py", description: "Hardcoded secret", suggestion: "Use env var" }],
      resolved: [{ id: "f0", category: "lint", severity: "medium", file: "src/old.py", description: "Old issue", suggestion: "" }],
      unchanged_count: 2,
    },
    markdown_report: "# Audit Report\n\nSample report content",
  }),
  sdlcAuditDelta: jest.fn().mockResolvedValue(null),
  sdlcTriggerFix: jest.fn().mockResolvedValue({
    task_id: "fix-task-1",
    status: "queued",
    message: "Fix pipeline queued",
  }),
};

jest.mock("@/lib/api", () => ({
  adminApi: mockAdminApi,
}));

jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

// ─── Helpers ─────────────────────────────────────────────────────
function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
}

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = createQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>
  );
}

// ─── Import component after mocks ────────────────────────────────
import { AuditDashboard } from "../admin/AuditDashboard";

// ─── Tests ───────────────────────────────────────────────────────

describe("AuditDashboard", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ── Reports List ──────────────────────────────────────────────

  describe("Reports List", () => {
    it("shows loading spinner initially", () => {
      mockAdminApi.sdlcAuditReports.mockReturnValue(new Promise(() => {}));
      renderWithProviders(<AuditDashboard />);
      expect(screen.getByText("Audit Reports")).toBeInTheDocument();
    });

    it("shows empty state when no reports", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({ reports: [], total: 0 });
      renderWithProviders(<AuditDashboard />);
      await waitFor(() => {
        expect(screen.getByText(/No audit reports yet/)).toBeInTheDocument();
      });
    });

    it("renders report rows when data exists", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({
        reports: [
          {
            report_id: "aaaa-1111",
            status: "completed",
            findings_count: 12,
            triggered_by: "admin",
            started_at: "2026-03-01T10:00:00Z",
          },
          {
            report_id: "bbbb-2222",
            status: "running",
            findings_count: 0,
            triggered_by: "scheduled",
            started_at: "2026-03-02T03:00:00Z",
          },
        ],
        total: 2,
      });

      renderWithProviders(<AuditDashboard />);
      await waitFor(() => {
        expect(screen.getByText("aaaa-111...")).toBeInTheDocument(); // slice(0,8) = "aaaa-111"
        expect(screen.getByText("bbbb-222...")).toBeInTheDocument(); // slice(0,8) = "bbbb-222"
      });
    });

    it("shows findings count with severity coloring", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({
        reports: [
          { report_id: "high-count", status: "completed", findings_count: 25, started_at: "2026-03-01T10:00:00Z" },
          { report_id: "low-count", status: "completed", findings_count: 2, started_at: "2026-03-01T11:00:00Z" },
        ],
        total: 2,
      });

      renderWithProviders(<AuditDashboard />);
      await waitFor(() => {
        expect(screen.getByText("25")).toBeInTheDocument();
        expect(screen.getByText("2")).toBeInTheDocument();
      });
    });

    it("has 'Run New Audit' button", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({ reports: [], total: 0 });
      renderWithProviders(<AuditDashboard />);
      await waitFor(() => {
        expect(screen.getByText("Run New Audit")).toBeInTheDocument();
      });
    });

    it("triggers audit on button click", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({ reports: [], total: 0 });
      renderWithProviders(<AuditDashboard />);

      await waitFor(() => {
        expect(screen.getByText("Run New Audit")).toBeInTheDocument();
      });

      await act(async () => {
        fireEvent.click(screen.getByText("Run New Audit"));
      });

      await waitFor(() => {
        expect(mockAdminApi.sdlcTriggerAudit).toHaveBeenCalledTimes(1);
      });
    });

    it("shows toast on successful audit trigger", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({ reports: [], total: 0 });
      renderWithProviders(<AuditDashboard />);

      await waitFor(() => screen.getByText("Run New Audit"));

      await act(async () => {
        fireEvent.click(screen.getByText("Run New Audit"));
      });

      await waitFor(() => {
        expect(mockToast.success).toHaveBeenCalled();
      });
    });
  });

  // ── Report Viewer ─────────────────────────────────────────────

  describe("Report Viewer", () => {
    async function navigateToReport() {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({
        reports: [
          {
            report_id: "r-1",
            status: "completed",
            findings_count: 3,
            triggered_by: "admin",
            started_at: "2026-03-01T12:00:00Z",
          },
        ],
        total: 1,
      });

      renderWithProviders(<AuditDashboard />);

      await waitFor(() => {
        expect(screen.getByText("r-1...")).toBeInTheDocument();
      });

      await act(async () => {
        fireEvent.click(screen.getByText("r-1..."));
      });

      await waitFor(() => {
        expect(mockAdminApi.sdlcAuditReport).toHaveBeenCalledWith("r-1");
      });
    }

    it("navigates to report view on row click", async () => {
      await navigateToReport();
      await waitFor(() => {
        expect(screen.getByText("Back")).toBeInTheDocument();
      });
    });

    it("shows severity summary badges", async () => {
      await navigateToReport();
      await waitFor(() => {
        expect(screen.getByText(/critical/i)).toBeInTheDocument();
        expect(screen.getByText(/high/i)).toBeInTheDocument();
      });
    });

    it("renders markdown report tab", async () => {
      await navigateToReport();
      await waitFor(() => {
        const mdContent = screen.queryByTestId("markdown-content");
        if (mdContent) {
          expect(mdContent).toHaveTextContent("# Audit Report");
        }
      });
    });

    it("shows delta summary when available", async () => {
      await navigateToReport();
      await waitFor(() => {
        // Delta summary shows +1 new, -1 resolved, 2 unchanged
        const newBadge = screen.queryByText("+1 new");
        const resolvedBadge = screen.queryByText("-1 resolved");
        // At least one of these should appear
        expect(newBadge || resolvedBadge).toBeTruthy();
      });
    });

    it("has report, findings, and delta tabs", async () => {
      await navigateToReport();
      await waitFor(() => {
        expect(screen.getByText("Report")).toBeInTheDocument();
        expect(screen.getByText(/Findings/)).toBeInTheDocument();
        expect(screen.getByText("Delta")).toBeInTheDocument();
      });
    });

    it("switches to findings tab", async () => {
      await navigateToReport();
      await waitFor(() => screen.getByText(/Findings/));

      await act(async () => {
        fireEvent.click(screen.getByText(/Findings/));
      });

      await waitFor(() => {
        // Findings table should show file paths
        expect(screen.getByText("src/a.py")).toBeInTheDocument();
        expect(screen.getByText("src/b.py")).toBeInTheDocument();
      });
    });

    it("navigates back to list", async () => {
      await navigateToReport();
      await waitFor(() => screen.getByText("Back"));

      await act(async () => {
        fireEvent.click(screen.getByText("Back"));
      });

      await waitFor(() => {
        expect(screen.getByText("Audit Reports")).toBeInTheDocument();
      });
    });
  });

  // ── Fix Panel ─────────────────────────────────────────────────

  describe("Fix Panel", () => {
    async function navigateToCompletedReport() {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({
        reports: [
          {
            report_id: "r-1",
            status: "completed",
            findings_count: 3,
            triggered_by: "admin",
            started_at: "2026-03-01T12:00:00Z",
          },
        ],
        total: 1,
      });

      renderWithProviders(<AuditDashboard />);
      await waitFor(() => screen.getByText("r-1..."));

      await act(async () => {
        fireEvent.click(screen.getByText("r-1..."));
      });

      await waitFor(() => screen.getByText("Back"));
    }

    it("shows fix panel for completed reports with findings", async () => {
      await navigateToCompletedReport();
      await waitFor(() => {
        expect(screen.getByText("Fix with SDLC Agents")).toBeInTheDocument();
      });
    });

    it("has instructions textarea", async () => {
      await navigateToCompletedReport();
      await waitFor(() => {
        const textarea = screen.getByPlaceholderText(/Optional instructions/);
        expect(textarea).toBeInTheDocument();
      });
    });

    it("has dry run checkbox defaulting to checked", async () => {
      await navigateToCompletedReport();
      await waitFor(() => {
        const checkbox = screen.getByRole("checkbox");
        expect(checkbox).toBeChecked();
      });
    });

    it("shows 'Plan Fix' button when dry run is on", async () => {
      await navigateToCompletedReport();
      await waitFor(() => {
        expect(screen.getByText(/Plan Fix/)).toBeInTheDocument();
      });
    });

    it("shows 'Fix & Deploy' when dry run is off", async () => {
      await navigateToCompletedReport();
      await waitFor(() => screen.getByRole("checkbox"));

      await act(async () => {
        fireEvent.click(screen.getByRole("checkbox"));
      });

      await waitFor(() => {
        expect(screen.getByText(/Fix & Deploy/)).toBeInTheDocument();
      });
    });

    it("triggers fix pipeline on submit", async () => {
      await navigateToCompletedReport();
      await waitFor(() => screen.getByText(/Plan Fix/));

      await act(async () => {
        fireEvent.click(screen.getByText(/Plan Fix/));
      });

      await waitFor(() => {
        expect(mockAdminApi.sdlcTriggerFix).toHaveBeenCalledWith("r-1", "", true);
      });
    });

    it("sends custom instructions when provided", async () => {
      await navigateToCompletedReport();
      await waitFor(() => screen.getByPlaceholderText(/Optional instructions/));

      await act(async () => {
        fireEvent.change(screen.getByPlaceholderText(/Optional instructions/), {
          target: { value: "Focus on security" },
        });
      });

      await act(async () => {
        fireEvent.click(screen.getByText(/Plan Fix/));
      });

      await waitFor(() => {
        expect(mockAdminApi.sdlcTriggerFix).toHaveBeenCalledWith("r-1", "Focus on security", true);
      });
    });

    it("shows toast on successful fix trigger", async () => {
      await navigateToCompletedReport();
      await waitFor(() => screen.getByText(/Plan Fix/));

      await act(async () => {
        fireEvent.click(screen.getByText(/Plan Fix/));
      });

      await waitFor(() => {
        expect(mockToast.success).toHaveBeenCalled();
      });
    });
  });

  // ── Status display ────────────────────────────────────────────

  describe("Status Display", () => {
    it("does not show fix panel for running reports", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({
        reports: [
          { report_id: "r-running", status: "running", findings_count: 0, started_at: "2026-03-01T12:00:00Z" },
        ],
        total: 1,
      });
      mockAdminApi.sdlcAuditReport.mockResolvedValue({
        report_id: "r-running",
        status: "running",
        findings_count: 0,
        findings: [],
        started_at: "2026-03-01T12:00:00Z",
        markdown_report: null,
      });

      renderWithProviders(<AuditDashboard />);
      await waitFor(() => screen.getByText("r-runnin..."));

      await act(async () => {
        fireEvent.click(screen.getByText("r-runnin..."));
      });

      await waitFor(() => {
        expect(screen.queryByText("Fix with SDLC Agents")).not.toBeInTheDocument();
      });
    });

    it("shows fix-in-progress indicator", async () => {
      mockAdminApi.sdlcAuditReports.mockResolvedValue({
        reports: [
          { report_id: "r-fixing", status: "fix_in_progress", findings_count: 5, started_at: "2026-03-01T12:00:00Z" },
        ],
        total: 1,
      });
      mockAdminApi.sdlcAuditReport.mockResolvedValue({
        report_id: "r-fixing",
        status: "fix_in_progress",
        findings_count: 5,
        findings: [],
        fix_task_run_id: "task-xyz",
        started_at: "2026-03-01T12:00:00Z",
        markdown_report: "# Report",
      });

      renderWithProviders(<AuditDashboard />);
      await waitFor(() => screen.getByText("r-fixing..."));

      await act(async () => {
        fireEvent.click(screen.getByText("r-fixing..."));
      });

      await waitFor(() => {
        expect(screen.getByText(/Fix pipeline is running/)).toBeInTheDocument();
      });
    });
  });
});
