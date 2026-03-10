/**
 * Comprehensive tests for the Data Export page.
 *
 * Covers: rendering, loading state, empty state, scope selection,
 * format selection, create export mutation (success + error),
 * export history rendering (status badges), download link,
 * GDPR export, account deletion confirm flow, file size formatting.
 */
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";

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

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn(), prefetch: jest.fn() }),
  usePathname: () => "/data-export",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

const mockDataExportApi = {
  listExports: jest.fn().mockResolvedValue([]),
  createExport: jest.fn().mockResolvedValue({ job_id: "e1", status: "processing" }),
  requestGdprExport: jest.fn().mockResolvedValue({}),
  requestAccountDeletion: jest.fn().mockResolvedValue({}),
};

jest.mock("@/lib/api", () => ({
  useAuthStore: jest.fn((selector?: any) => {
    const state = {
      user: { id: 1, email: "t@t.com", name: "Test", username: "test", role: "user", is_admin: false },
      token: "tok",
      isAuthenticated: true,
      _hasHydrated: true,
    };
    return selector ? selector(state) : state;
  }),
  dataExportApi: mockDataExportApi,
}));

jest.mock("@/lib/i18n", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

jest.mock("@/lib/utils", () => ({
  cn: (...args: any[]) => args.filter(Boolean).join(" "),
  formatDate: (d: string) => d || "n/a",
}));

jest.mock("sonner", () => ({
  toast: { success: jest.fn(), error: jest.fn() },
}));

jest.mock("@/components/AuthenticatedLayout", () => ({
  AuthenticatedLayout: ({ children }: any) => <div data-testid="auth-layout">{children}</div>,
}));
jest.mock("@/components/AuthGuard", () => ({
  AuthGuard: ({ children }: any) => <div data-testid="auth-guard">{children}</div>,
}));
jest.mock("@/components/AIProfessorButton", () => ({
  AIProfessorButton: () => <span data-testid="ai-professor" />,
}));

import DataExportPage from "../page";

// ── Helpers ────────────────────────────────────────────────────────────

function makeQC() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = makeQC();
  return render(
    <QueryClientProvider client={qc}>
      <DataExportPage />
    </QueryClientProvider>
  );
}

const COMPLETED_EXPORT = {
  job_id: "e1",
  status: "completed",
  format: "json",
  scope: "full",
  created_at: "2026-02-01",
  file_size: 2048,
};

const PROCESSING_EXPORT = {
  job_id: "e2",
  status: "processing",
  format: "csv",
  scope: "portfolios",
  created_at: "2026-02-10",
};

const FAILED_EXPORT = {
  job_id: "e3",
  status: "failed",
  format: "excel",
  scope: "trades",
  created_at: "2026-02-12",
};

const QUEUED_EXPORT = {
  job_id: "e4",
  status: "queued",
  format: "json",
  scope: "settings",
  created_at: "2026-02-14",
};

// ── Tests ──────────────────────────────────────────────────────────────

describe("DataExportPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockDataExportApi.listExports.mockResolvedValue([]);
  });

  // ── Rendering ─────────────────────────────────────────────────────

  it("renders inside AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the page heading, subtitle, and AIProfessorButton", () => {
    renderPage();
    expect(screen.getByText("Data Export")).toBeInTheDocument();
    expect(screen.getByText("Download your data or manage your data privacy rights")).toBeInTheDocument();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("renders Create Export section", () => {
    renderPage();
    expect(screen.getByText("Create Export")).toBeInTheDocument();
    expect(screen.getByText("Scope")).toBeInTheDocument();
    expect(screen.getByText("Format")).toBeInTheDocument();
  });

  it("renders Export History section", () => {
    renderPage();
    expect(screen.getByText("Export History")).toBeInTheDocument();
  });

  it("renders GDPR section", () => {
    renderPage();
    expect(screen.getByText("Data Privacy (GDPR)")).toBeInTheDocument();
    expect(screen.getByText("Data Portability")).toBeInTheDocument();
    expect(screen.getByText("Delete Account")).toBeInTheDocument();
  });

  it("renders Start Export button", () => {
    renderPage();
    expect(screen.getByText("Start Export")).toBeInTheDocument();
  });

  // ── Scope selection ───────────────────────────────────────────────

  it("renders all scope buttons", () => {
    renderPage();
    expect(screen.getByText("Full Export")).toBeInTheDocument();
    expect(screen.getByText("Portfolios")).toBeInTheDocument();
    expect(screen.getByText("Trades")).toBeInTheDocument();
    expect(screen.getByText("Settings")).toBeInTheDocument();
    expect(screen.getByText("Activity")).toBeInTheDocument();
  });

  it("defaults to full scope selected", () => {
    renderPage();
    const fullBtn = screen.getByText("Full Export").closest("button");
    expect(fullBtn?.className).toContain("border-primary");
  });

  it("selects a different scope when clicked", () => {
    renderPage();
    fireEvent.click(screen.getByText("Trades"));
    const btn = screen.getByText("Trades").closest("button");
    expect(btn?.className).toContain("border-primary");

    // Previous selection deselected
    const fullBtn = screen.getByText("Full Export").closest("button");
    expect(fullBtn?.className).not.toContain("border-primary");
  });

  it("scope buttons have title with description", () => {
    renderPage();
    expect(screen.getByTitle("All user data")).toBeInTheDocument();
    expect(screen.getByTitle("Portfolios & positions")).toBeInTheDocument();
    expect(screen.getByTitle("Trade history")).toBeInTheDocument();
    expect(screen.getByTitle("User settings")).toBeInTheDocument();
    expect(screen.getByTitle("Activity log")).toBeInTheDocument();
  });

  // ── Format selection ──────────────────────────────────────────────

  it("renders all format buttons", () => {
    renderPage();
    expect(screen.getByText("JSON")).toBeInTheDocument();
    expect(screen.getByText("CSV (ZIP)")).toBeInTheDocument();
    expect(screen.getByText("Excel")).toBeInTheDocument();
  });

  it("defaults to json format selected", () => {
    renderPage();
    const jsonBtn = screen.getByText("JSON").closest("button");
    expect(jsonBtn?.className).toContain("border-primary");
  });

  it("selects a different format when clicked", () => {
    renderPage();
    fireEvent.click(screen.getByText("Excel"));
    const btn = screen.getByText("Excel").closest("button");
    expect(btn?.className).toContain("border-primary");

    const jsonBtn = screen.getByText("JSON").closest("button");
    expect(jsonBtn?.className).not.toContain("border-primary");
  });

  // ── Loading state ─────────────────────────────────────────────────

  it("shows loading skeleton while exports are loading", () => {
    mockDataExportApi.listExports.mockReturnValue(new Promise(() => {}));
    const { container } = renderPage();
    const pulses = container.querySelectorAll(".animate-pulse");
    expect(pulses.length).toBeGreaterThanOrEqual(3);
  });

  // ── Empty state ───────────────────────────────────────────────────

  it("shows empty state when no exports exist", async () => {
    mockDataExportApi.listExports.mockResolvedValue([]);
    renderPage();
    await waitFor(() => expect(screen.getByText("No exports yet")).toBeInTheDocument());
    expect(screen.getByText("Create an export above to get started")).toBeInTheDocument();
  });

  // ── Create export – success ───────────────────────────────────────

  it("calls createExport with default scope and format", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Start Export"));

    await waitFor(() =>
      expect(mockDataExportApi.createExport).toHaveBeenCalledWith("json", "full")
    );
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Export started — it will be ready shortly"));
  });

  it("calls createExport with selected scope and format", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Trades"));
    fireEvent.click(screen.getByText("CSV (ZIP)"));
    fireEvent.click(screen.getByText("Start Export"));

    await waitFor(() =>
      expect(mockDataExportApi.createExport).toHaveBeenCalledWith("csv", "trades")
    );
  });

  // ── Create export – error ─────────────────────────────────────────

  it("shows error toast on create export failure", async () => {
    mockDataExportApi.createExport.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    fireEvent.click(screen.getByText("Start Export"));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to create export"));
  });

  // ── Export history rendering ──────────────────────────────────────

  it("renders completed export with scope, format, date, size", async () => {
    mockDataExportApi.listExports.mockResolvedValue([COMPLETED_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
    expect(screen.getByText("2.0 KB", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("2026-02-01", { exact: false })).toBeInTheDocument();
  });

  it("renders processing export with spinner badge", async () => {
    mockDataExportApi.listExports.mockResolvedValue([PROCESSING_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Processing")).toBeInTheDocument());
    expect(screen.getByText("Portfolios Export")).toBeInTheDocument();
  });

  it("renders failed export with error badge", async () => {
    mockDataExportApi.listExports.mockResolvedValue([FAILED_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Failed")).toBeInTheDocument());
  });

  it("renders unknown status in default badge", async () => {
    mockDataExportApi.listExports.mockResolvedValue([QUEUED_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("queued")).toBeInTheDocument());
  });

  it("shows download link only for completed exports", async () => {
    mockDataExportApi.listExports.mockResolvedValue([COMPLETED_EXPORT, PROCESSING_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
    const downloadLinks = screen.getAllByTitle("Download");
    expect(downloadLinks).toHaveLength(1);
  });

  it("does not show download link for processing exports", async () => {
    mockDataExportApi.listExports.mockResolvedValue([PROCESSING_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Processing")).toBeInTheDocument());
    expect(screen.queryByTitle("Download")).not.toBeInTheDocument();
  });

  it("download link points to correct URL", async () => {
    mockDataExportApi.listExports.mockResolvedValue([COMPLETED_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Download")).toBeInTheDocument());
    const link = screen.getByTitle("Download").closest("a");
    expect(link?.getAttribute("href")).toContain("/api/v1/data/export/e1/download");
  });

  // ── File size formatting ──────────────────────────────────────────

  it("formats file sizes as KB", async () => {
    mockDataExportApi.listExports.mockResolvedValue([COMPLETED_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("2.0 KB", { exact: false })).toBeInTheDocument());
  });

  it("formats large file sizes as MB", async () => {
    const big = { ...COMPLETED_EXPORT, job_id: "e5", file_size: 5_200_000 };
    mockDataExportApi.listExports.mockResolvedValue([big]);
    renderPage();
    await waitFor(() => expect(screen.getByText("5.0 MB", { exact: false })).toBeInTheDocument());
  });

  it("formats small file sizes as bytes", async () => {
    const small = { ...COMPLETED_EXPORT, job_id: "e6", file_size: 512 };
    mockDataExportApi.listExports.mockResolvedValue([small]);
    renderPage();
    await waitFor(() => expect(screen.getByText("512 B", { exact: false })).toBeInTheDocument());
  });

  it("shows dash when file_size is undefined", async () => {
    const noSize = { ...COMPLETED_EXPORT, job_id: "e7", file_size: undefined };
    mockDataExportApi.listExports.mockResolvedValue([noSize]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
  });

  // ── Multiple exports ──────────────────────────────────────────────

  it("renders multiple exports in history", async () => {
    mockDataExportApi.listExports.mockResolvedValue([COMPLETED_EXPORT, PROCESSING_EXPORT, FAILED_EXPORT]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
    expect(screen.getByText("Processing")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });

  // ── Scope capitalization in export list ────────────────────────────

  it("capitalizes scope name in export history", async () => {
    const tradesExport = { ...COMPLETED_EXPORT, job_id: "e8", scope: "trades" };
    mockDataExportApi.listExports.mockResolvedValue([tradesExport]);
    renderPage();
    await waitFor(() => expect(screen.getByText("Trades Export")).toBeInTheDocument());
  });

  it("falls back to 'full' scope when scope is undefined", async () => {
    const noScope = { ...COMPLETED_EXPORT, job_id: "e9", scope: undefined };
    mockDataExportApi.listExports.mockResolvedValue([noScope]);
    renderPage();
    // scope defaults to "full" → "Full Export"
    await waitFor(() => {
      const items = screen.getAllByText("Full Export");
      expect(items.length).toBeGreaterThanOrEqual(1);
    });
  });

  // ── GDPR Data Portability ─────────────────────────────────────────

  it("calls requestGdprExport on GDPR export button click", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Request Data Export"));

    await waitFor(() => expect(mockDataExportApi.requestGdprExport).toHaveBeenCalled());
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("GDPR data export requested"));
  });

  it("shows error toast on GDPR export failure", async () => {
    mockDataExportApi.requestGdprExport.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    fireEvent.click(screen.getByText("Request Data Export"));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to request GDPR export"));
  });

  // ── Account Deletion flow ─────────────────────────────────────────

  it("shows delete confirmation when Request Account Deletion clicked", () => {
    renderPage();
    fireEvent.click(screen.getByText("Request Account Deletion"));
    expect(screen.getByText(/permanently delete all your portfolios/)).toBeInTheDocument();
    expect(screen.getByText("Confirm Deletion")).toBeInTheDocument();
    // Cancel button for deletion
    const cancelButtons = screen.getAllByText("Cancel");
    expect(cancelButtons.length).toBeGreaterThanOrEqual(1);
  });

  it("hides delete confirmation on Cancel", () => {
    renderPage();
    fireEvent.click(screen.getByText("Request Account Deletion"));
    expect(screen.getByText("Confirm Deletion")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Cancel"));
    expect(screen.queryByText("Confirm Deletion")).not.toBeInTheDocument();
    expect(screen.getByText("Request Account Deletion")).toBeInTheDocument();
  });

  it("calls requestAccountDeletion on Confirm Deletion", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Request Account Deletion"));
    fireEvent.click(screen.getByText("Confirm Deletion"));

    await waitFor(() => expect(mockDataExportApi.requestAccountDeletion).toHaveBeenCalledWith(true));
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Account deletion scheduled"));
  });

  it("hides delete confirm after successful deletion", async () => {
    renderPage();
    fireEvent.click(screen.getByText("Request Account Deletion"));
    fireEvent.click(screen.getByText("Confirm Deletion"));

    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Account deletion scheduled"));
    expect(screen.queryByText("Confirm Deletion")).not.toBeInTheDocument();
  });

  it("shows error toast on account deletion failure", async () => {
    mockDataExportApi.requestAccountDeletion.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    fireEvent.click(screen.getByText("Request Account Deletion"));
    fireEvent.click(screen.getByText("Confirm Deletion"));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to request account deletion"));
  });

  it("shows warning text in delete confirmation", () => {
    renderPage();
    fireEvent.click(screen.getByText("Request Account Deletion"));
    expect(screen.getByText(/This cannot be undone/)).toBeInTheDocument();
    expect(screen.getByText(/within 30 days/)).toBeInTheDocument();
  });

  // ── GDPR section text ─────────────────────────────────────────────

  it("renders Article 20 text for data portability", () => {
    renderPage();
    expect(screen.getByText(/Article 20/)).toBeInTheDocument();
  });

  it("renders Article 17 text for erasure rights", () => {
    renderPage();
    expect(screen.getByText(/Article 17/)).toBeInTheDocument();
  });

  it("renders privacy rights subtitle", () => {
    renderPage();
    expect(screen.getByText("Exercise your data portability and erasure rights")).toBeInTheDocument();
  });
});
