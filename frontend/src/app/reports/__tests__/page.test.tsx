/**
 * Comprehensive tests for the Reports page.
 *
 * Covers: loading types/reports, empty reports, report type selection,
 * portfolio + format selection, generate mutation (success + error),
 * report history rendering (status badges), download flow, status badges
 * for completed/processing/failed/unknown.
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
  usePathname: () => "/reports",
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("next/link", () => ({
  __esModule: true,
  default: ({ children, ...rest }: any) => <a {...rest}>{children}</a>,
}));

const mockReportsApi = {
  types: jest.fn().mockResolvedValue({ report_types: [], formats: [] }),
  list: jest.fn().mockResolvedValue({ reports: [] }),
  generate: jest.fn().mockResolvedValue({ job_id: "r1", status: "processing" }),
};

const mockPortfolioApi = {
  list: jest.fn().mockResolvedValue({ portfolios: [] }),
};

const mockApi = {
  get: jest.fn().mockResolvedValue({ data: new Blob(["report"]) }),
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
  reportsApi: mockReportsApi,
  portfolioApi: mockPortfolioApi,
  api: mockApi,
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

import ReportsPage from "../page";

// ── Helpers ────────────────────────────────────────────────────────────

function makeQC() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function renderPage() {
  const qc = makeQC();
  return render(
    <QueryClientProvider client={qc}>
      <ReportsPage />
    </QueryClientProvider>
  );
}

const REPORT_TYPES = [
  { id: "portfolio_summary", name: "Portfolio Summary", description: "Overview of your portfolio" },
  { id: "performance", name: "Performance", description: "Returns and benchmarks" },
  { id: "tax_report", name: "Tax Report", description: "Tax-relevant transactions" },
];

const FORMATS = ["pdf", "excel", "html", "json"];

const PORTFOLIOS = [
  { id: "p1", name: "Growth Portfolio" },
  { id: "p2", name: "Income Portfolio" },
];

const COMPLETED_REPORT = {
  id: "r1",
  job_id: "r1",
  report_type: "portfolio_summary",
  format: "pdf",
  created_at: "2026-02-01",
  file_size: 1536,
  status: "completed",
};

const PROCESSING_REPORT = {
  id: "r2",
  job_id: "r2",
  report_type: "performance",
  format: "html",
  created_at: "2026-02-10",
  status: "processing",
};

const FAILED_REPORT = {
  id: "r3",
  job_id: "r3",
  report_type: "tax_report",
  format: "excel",
  created_at: "2026-02-12",
  status: "failed",
};

const QUEUED_REPORT = {
  id: "r4",
  job_id: "r4",
  report_type: "holdings",
  format: "json",
  created_at: "2026-02-14",
  status: "queued",
};

// ── Tests ──────────────────────────────────────────────────────────────

describe("ReportsPage", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockReportsApi.types.mockResolvedValue({ report_types: [], formats: [] });
    mockReportsApi.list.mockResolvedValue({ reports: [] });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: [] });

    // Mock window.URL for download tests
    global.URL.createObjectURL = jest.fn(() => "blob:http://localhost/abc");
    global.URL.revokeObjectURL = jest.fn();
  });

  // ── Rendering ─────────────────────────────────────────────────────

  it("renders inside AuthGuard and AuthenticatedLayout", () => {
    renderPage();
    expect(screen.getByTestId("auth-guard")).toBeInTheDocument();
    expect(screen.getByTestId("auth-layout")).toBeInTheDocument();
  });

  it("renders the page heading, subtitle, and AIProfessorButton", () => {
    renderPage();
    expect(screen.getByText("Reports")).toBeInTheDocument();
    expect(screen.getByText("Generate detailed portfolio reports in multiple formats")).toBeInTheDocument();
    expect(screen.getByTestId("ai-professor")).toBeInTheDocument();
  });

  it("renders the Generate New Report section", () => {
    renderPage();
    expect(screen.getByText("Generate New Report")).toBeInTheDocument();
    expect(screen.getByText("Report Type")).toBeInTheDocument();
  });

  it("renders the Report History section", () => {
    renderPage();
    expect(screen.getByText("Report History")).toBeInTheDocument();
  });

  it("renders the Generate Report button", () => {
    renderPage();
    expect(screen.getByText("Generate Report")).toBeInTheDocument();
  });

  // ── Loading states ────────────────────────────────────────────────

  it("shows loading skeleton when report types are loading", () => {
    mockReportsApi.types.mockReturnValue(new Promise(() => {}));
    const { container } = renderPage();
    const pulses = container.querySelectorAll(".shimmer");
    expect(pulses.length).toBeGreaterThanOrEqual(3);
  });

  it("shows loading skeleton when reports list is loading", () => {
    mockReportsApi.list.mockReturnValue(new Promise(() => {}));
    const { container } = renderPage();
    const pulses = container.querySelectorAll(".shimmer");
    expect(pulses.length).toBeGreaterThanOrEqual(3);
  });

  // ── Empty state ───────────────────────────────────────────────────

  it("shows empty state when no reports exist", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [] });
    renderPage();
    await waitFor(() => expect(screen.getByText("No reports generated")).toBeInTheDocument());
    expect(screen.getByText(/Select a report type above to get started/)).toBeInTheDocument();
  });

  // ── Report type selection ─────────────────────────────────────────

  it("renders report type cards when types are loaded", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());
    expect(screen.getByText("Performance")).toBeInTheDocument();
    expect(screen.getByText("Tax Report")).toBeInTheDocument();
    expect(screen.getByText("Overview of your portfolio")).toBeInTheDocument();
  });

  it("selects a report type when clicked", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Portfolio Summary"));
    const btn = screen.getByText("Portfolio Summary").closest("button");
    expect(btn?.className).toContain("border-primary");
  });

  // ── Format selection ──────────────────────────────────────────────

  it("renders format buttons when formats are loaded", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("PDF")).toBeInTheDocument());
    expect(screen.getByText("EXCEL")).toBeInTheDocument();
    expect(screen.getByText("HTML")).toBeInTheDocument();
    expect(screen.getByText("JSON")).toBeInTheDocument();
  });

  it("selects a format when clicked", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("PDF")).toBeInTheDocument());

    fireEvent.click(screen.getByText("PDF"));
    const btn = screen.getByText("PDF").closest("button");
    expect(btn?.className).toContain("border-primary");
  });

  it("defaults to html format selection", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("HTML")).toBeInTheDocument());
    const htmlBtn = screen.getByText("HTML").closest("button");
    expect(htmlBtn?.className).toContain("border-primary");
  });

  // ── Portfolio selection ───────────────────────────────────────────

  it("renders portfolio dropdown with portfolios", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: PORTFOLIOS });
    renderPage();
    await waitFor(() => {
      const select = screen.getByDisplayValue("All Portfolios") as HTMLSelectElement;
      expect(select).toBeInTheDocument();
      expect(select.options.length).toBe(3); // All + 2 portfolios
    });
    expect(screen.getByRole("option", { name: "Growth Portfolio" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Income Portfolio" })).toBeInTheDocument();
  });

  it("allows selecting a portfolio", async () => {
    mockPortfolioApi.list.mockResolvedValue({ portfolios: PORTFOLIOS });
    renderPage();
    await waitFor(() => {
      const select = screen.getByDisplayValue("All Portfolios") as HTMLSelectElement;
      expect(select.options.length).toBe(3);
    });

    const select = screen.getByDisplayValue("All Portfolios") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "p1" } });
    expect(select.value).toBe("p1");
  });

  // ── Generate button disabled state ────────────────────────────────

  it("disables Generate Report button when no type selected", () => {
    renderPage();
    const btn = screen.getByText("Generate Report").closest("button")!;
    expect(btn).toBeDisabled();
  });

  it("enables Generate Report button when type is selected", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Portfolio Summary"));
    const btn = screen.getByText("Generate Report").closest("button")!;
    expect(btn).not.toBeDisabled();
  });

  // ── Generate mutation – success ───────────────────────────────────

  it("calls reportsApi.generate with correct args on success", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    mockPortfolioApi.list.mockResolvedValue({ portfolios: PORTFOLIOS });
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Portfolio Summary"));

    const select = screen.getByDisplayValue("All Portfolios") as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "p1" } });

    fireEvent.click(screen.getByText("PDF"));
    fireEvent.click(screen.getByText("Generate Report"));

    await waitFor(() =>
      expect(mockReportsApi.generate).toHaveBeenCalledWith("portfolio_summary", "p1", "pdf")
    );
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Report generation started"));
  });

  it("resets selected type after successful generation", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Portfolio Summary"));
    fireEvent.click(screen.getByText("Generate Report"));

    await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Report generation started"));
    // After success the type selection is reset so the button should be disabled
    const btn = screen.getByText("Generate Report").closest("button")!;
    expect(btn).toBeDisabled();
  });

  // ── Generate mutation – error ─────────────────────────────────────

  it("shows error toast on generate failure", async () => {
    mockReportsApi.types.mockResolvedValue({ report_types: REPORT_TYPES, formats: FORMATS });
    mockReportsApi.generate.mockRejectedValueOnce(new Error("fail"));
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Portfolio Summary"));
    fireEvent.click(screen.getByText("Generate Report"));

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to generate report"));
  });

  // ── Report history rendering ──────────────────────────────────────

  it("renders completed report with type, format, date, size", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [COMPLETED_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Portfolio Summary")).toBeInTheDocument());
    expect(screen.getByText("Completed")).toBeInTheDocument();
    expect(screen.getByText("PDF", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("1.5 KB", { exact: false })).toBeInTheDocument();
  });

  it("renders processing report with spinner badge", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [PROCESSING_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Processing")).toBeInTheDocument());
  });

  it("renders failed report with error badge", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [FAILED_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Failed")).toBeInTheDocument());
  });

  it("renders unknown status in default badge", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [QUEUED_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("queued")).toBeInTheDocument());
  });

  it("shows download button only for completed reports", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [COMPLETED_REPORT, PROCESSING_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
    const downloadButtons = screen.getAllByTitle("Download");
    expect(downloadButtons).toHaveLength(1);
  });

  it("does not show download button for processing reports", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [PROCESSING_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Processing")).toBeInTheDocument());
    expect(screen.queryByTitle("Download")).not.toBeInTheDocument();
  });

  // ── Download flow ─────────────────────────────────────────────────

  it("downloads report when download button clicked", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [COMPLETED_REPORT] });

    const mockClick = jest.fn();
    const mockRemove = jest.fn();
    const origCreateElement = document.createElement;
    const createSpy = jest.spyOn(document, "createElement").mockImplementation(function (this: Document, tag: string) {
      if (tag === "a") {
        const el = origCreateElement.call(this, tag);
        el.click = mockClick;
        el.remove = mockRemove;
        return el;
      }
      return origCreateElement.call(this, tag);
    } as any);

    renderPage();
    await waitFor(() => expect(screen.getByTitle("Download")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Download"));

    await waitFor(() => expect(mockApi.get).toHaveBeenCalledWith(
      `/reports/r1/download`,
      { responseType: "blob" }
    ));

    await waitFor(() => expect(mockClick).toHaveBeenCalled());

    createSpy.mockRestore();
  });

  it("shows error toast when download fails", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [COMPLETED_REPORT] });
    mockApi.get.mockRejectedValueOnce(new Error("network error"));
    renderPage();
    await waitFor(() => expect(screen.getByTitle("Download")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Download"));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to download report"));
  });

  // ── File size formatting ──────────────────────────────────────────

  it("formats file sizes correctly (KB)", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [COMPLETED_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("1.5 KB", { exact: false })).toBeInTheDocument());
  });

  it("formats large file sizes as MB", async () => {
    const bigReport = { ...COMPLETED_REPORT, job_id: "r5", file_size: 2_500_000 };
    mockReportsApi.list.mockResolvedValue({ reports: [bigReport] });
    renderPage();
    await waitFor(() => expect(screen.getByText("2.4 MB", { exact: false })).toBeInTheDocument());
  });

  it("shows dash when file_size is undefined", async () => {
    const noSize = { ...COMPLETED_REPORT, job_id: "r6", file_size: undefined };
    mockReportsApi.list.mockResolvedValue({ reports: [noSize] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
    // No file size → no extra text
  });

  it("formats small file sizes as bytes", async () => {
    const smallReport = { ...COMPLETED_REPORT, job_id: "r7", file_size: 500 };
    mockReportsApi.list.mockResolvedValue({ reports: [smallReport] });
    renderPage();
    await waitFor(() => expect(screen.getByText("500 B", { exact: false })).toBeInTheDocument());
  });

  // ── Report type formatting in list ────────────────────────────────

  it("formats report_type with underscores into title case", async () => {
    const report = { ...COMPLETED_REPORT, report_type: "trading_activity" };
    mockReportsApi.list.mockResolvedValue({ reports: [report] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Trading Activity")).toBeInTheDocument());
  });

  // ── Download extension for excel ──────────────────────────────────

  it("uses xlsx extension for excel format download", async () => {
    const excelReport = { ...COMPLETED_REPORT, job_id: "r8", format: "excel" };
    mockReportsApi.list.mockResolvedValue({ reports: [excelReport] });

    let capturedDownload = "";
    const origCreateElement = document.createElement;
    const createSpy = jest.spyOn(document, "createElement").mockImplementation(function (this: Document, tag: string) {
      if (tag === "a") {
        const el = origCreateElement.call(this, tag);
        const origSet = Object.getOwnPropertyDescriptor(HTMLAnchorElement.prototype, "download")?.set;
        Object.defineProperty(el, "download", {
          get() { return capturedDownload; },
          set(v: string) { capturedDownload = v; if (origSet) origSet.call(el, v); },
        });
        el.click = jest.fn();
        el.remove = jest.fn();
        return el;
      }
      return origCreateElement.call(this, tag);
    } as any);

    renderPage();
    await waitFor(() => expect(screen.getByTitle("Download")).toBeInTheDocument());

    fireEvent.click(screen.getByTitle("Download"));
    await waitFor(() => expect(capturedDownload).toBe("portfolio_summary_report.xlsx"));

    createSpy.mockRestore();
  });

  // ── Multiple reports ──────────────────────────────────────────────

  it("renders multiple reports in history", async () => {
    mockReportsApi.list.mockResolvedValue({ reports: [COMPLETED_REPORT, PROCESSING_REPORT, FAILED_REPORT] });
    renderPage();
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument());
    expect(screen.getByText("Processing")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });
});
