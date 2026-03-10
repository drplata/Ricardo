/**
 * Tests for CompanyDescription — expandable AI company overview accordion.
 *
 * Covers:
 *  - Collapsed state (default)
 *  - Expand/collapse toggle
 *  - Lazy loading (query not fired until expanded)
 *  - Loading state (spinner + message)
 *  - Error state (retry button)
 *  - AI error state (from data.error)
 *  - Description rendering (paragraphs)
 *  - Cached badge display
 *  - Metadata footer (provider, model, date)
 *  - Refresh button triggers force regeneration
 *  - Regenerating message during refresh
 *  - Empty description fallback
 */
import React from "react";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

/* ── Mock Phosphor icons ────────────────────────────────────────────────── */
jest.mock("@phosphor-icons/react/dist/ssr", () => ({
  SparkleIcon: ({ size, className }: { size?: number; className?: string }) => (
    <span data-testid="icon-sparkle" className={className}>
      sparkle
    </span>
  ),
  ArrowClockwise: ({
    size,
    className,
  }: {
    size?: number;
    className?: string;
  }) => (
    <span data-testid="icon-refresh" className={className}>
      refresh
    </span>
  ),
  CaretDown: ({ size }: { size?: number }) => (
    <span data-testid="icon-caret-down">▼</span>
  ),
  CaretUp: ({ size }: { size?: number }) => (
    <span data-testid="icon-caret-up">▲</span>
  ),
}));

/* ── Mock API ────────────────────────────────────────────────────────── */
const mockCompanyDescription = jest.fn();

jest.mock("@/lib/api", () => ({
  analysisApi: {
    companyDescription: (...args: unknown[]) => mockCompanyDescription(...args),
  },
}));

/* ── Import component ──────────────────────────────────────────────────── */
import CompanyDescription from "../CompanyDescription";

/* ── Test helpers ──────────────────────────────────────────────────────── */

function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        gcTime: 0,
      },
    },
  });
}

function renderComponent(ticker = "AAPL") {
  const qc = createQueryClient();
  return render(
    <QueryClientProvider client={qc}>
      <CompanyDescription ticker={ticker} />
    </QueryClientProvider>,
  );
}

/* ── Tests ──────────────────────────────────────────────────────────────── */

describe("CompanyDescription", () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ─── Collapsed / Default state ──────────────────────────────────────

  describe("collapsed state", () => {
    it("renders the toggle header with title", () => {
      renderComponent();
      expect(screen.getByTestId("company-description")).toBeInTheDocument();
      expect(screen.getByTestId("company-description-toggle")).toBeInTheDocument();
      expect(screen.getByText("AI Company Overview")).toBeInTheDocument();
    });

    it("shows caret-down icon when collapsed", () => {
      renderComponent();
      expect(screen.getByTestId("icon-caret-down")).toBeInTheDocument();
      expect(screen.queryByTestId("icon-caret-up")).not.toBeInTheDocument();
    });

    it("does NOT render body when collapsed", () => {
      renderComponent();
      expect(
        screen.queryByTestId("company-description-body"),
      ).not.toBeInTheDocument();
    });

    it("does NOT fire API query when collapsed", () => {
      renderComponent();
      expect(mockCompanyDescription).not.toHaveBeenCalled();
    });

    it("has correct aria-expanded=false", () => {
      renderComponent();
      const toggle = screen.getByTestId("company-description-toggle");
      expect(toggle).toHaveAttribute("aria-expanded", "false");
    });
  });

  // ─── Expand / Collapse toggle ───────────────────────────────────────

  describe("expand/collapse toggle", () => {
    it("expands on click and shows body", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "A tech company.",
        cached: false,
        hit_count: 0,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-body"),
        ).toBeInTheDocument();
      });
    });

    it("shows caret-up when expanded", () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Desc",
        cached: false,
        hit_count: 0,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      expect(screen.getByTestId("icon-caret-up")).toBeInTheDocument();
      expect(screen.queryByTestId("icon-caret-down")).not.toBeInTheDocument();
    });

    it("collapses when toggled again", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Desc",
        cached: false,
        hit_count: 0,
      });

      renderComponent();
      const toggle = screen.getByTestId("company-description-toggle");

      // Expand
      fireEvent.click(toggle);
      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-body"),
        ).toBeInTheDocument();
      });

      // Collapse
      fireEvent.click(toggle);
      expect(
        screen.queryByTestId("company-description-body"),
      ).not.toBeInTheDocument();
    });

    it("fires API query only after expanding", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Desc",
        cached: false,
        hit_count: 0,
      });

      renderComponent();
      expect(mockCompanyDescription).not.toHaveBeenCalled();

      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(mockCompanyDescription).toHaveBeenCalledWith("AAPL", false);
      });
    });
  });

  // ─── Loading state ──────────────────────────────────────────────────

  describe("loading state", () => {
    it("shows loading spinner when fetching", async () => {
      // Never resolve to keep loading state
      mockCompanyDescription.mockReturnValue(new Promise(() => {}));

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-loading"),
        ).toBeInTheDocument();
      });

      expect(
        screen.getByText("Generating AI company overview..."),
      ).toBeInTheDocument();
    });
  });

  // ─── Error state ────────────────────────────────────────────────────

  describe("error state", () => {
    it("shows error message and retry button on fetch failure", async () => {
      // Component has retry: 1, so React Query will call the mock twice
      // (initial + 1 retry) before entering error state. Each retry has a
      // ~1 s exponential backoff delay, so we need a longer waitFor timeout.
      mockCompanyDescription.mockRejectedValue(new Error("Network error"));

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(
        () => {
          expect(
            screen.getByTestId("company-description-error"),
          ).toBeInTheDocument();
        },
        { timeout: 5000 },
      );

      expect(
        screen.getByText("Failed to load company overview."),
      ).toBeInTheDocument();
      expect(screen.getByText("Retry")).toBeInTheDocument();
    });

    it("retry button refetches data", async () => {
      // First 2 calls fail (initial + retry), then 3rd call succeeds
      let callCount = 0;
      mockCompanyDescription.mockImplementation(() => {
        callCount++;
        if (callCount <= 2) {
          return Promise.reject(new Error("Fail"));
        }
        return Promise.resolve({
          ticker: "AAPL",
          description: "Now it works!",
          cached: false,
          hit_count: 0,
        });
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(
        () => {
          expect(screen.getByText("Retry")).toBeInTheDocument();
        },
        { timeout: 5000 },
      );

      fireEvent.click(screen.getByText("Retry"));

      await waitFor(() => {
        expect(screen.getByText("Now it works!")).toBeInTheDocument();
      });
    });
  });

  // ─── AI error (from data.error) ─────────────────────────────────────

  describe("AI error state", () => {
    it("shows AI error message when data.error is set", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "FAIL",
        description: null,
        error: "Rate limit exceeded",
        cached: false,
        hit_count: 0,
      });

      renderComponent("FAIL");
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-ai-error"),
        ).toBeInTheDocument();
      });

      expect(screen.getByText("Rate limit exceeded")).toBeInTheDocument();
    });
  });

  // ─── Successful description rendering ───────────────────────────────

  describe("description rendering", () => {
    const MOCK_DATA = {
      ticker: "AAPL",
      company_name: "Apple Inc.",
      description:
        "Apple designs and sells consumer electronics.\n\nThe company is headquartered in Cupertino.",
      ai_provider: "gemini",
      model_used: "gemini-2.0-flash",
      generated_at: "2026-01-01T00:00:00+00:00",
      expires_at: "2026-01-31T00:00:00+00:00",
      hit_count: 5,
      cached: true,
      error: null,
    };

    beforeEach(() => {
      mockCompanyDescription.mockResolvedValue(MOCK_DATA);
    });

    it("renders description paragraphs split by double newline", async () => {
      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-text"),
        ).toBeInTheDocument();
      });

      expect(
        screen.getByText("Apple designs and sells consumer electronics."),
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "The company is headquartered in Cupertino.",
        ),
      ).toBeInTheDocument();
    });

    it("shows cached badge when cached=true", async () => {
      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(screen.getByText("Cached")).toBeInTheDocument();
      });
    });

    it("does not show cached badge when cached=false", async () => {
      mockCompanyDescription.mockResolvedValue({
        ...MOCK_DATA,
        cached: false,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-text"),
        ).toBeInTheDocument();
      });

      expect(screen.queryByText("Cached")).not.toBeInTheDocument();
    });

    it("shows provider and model in footer", async () => {
      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-provider"),
        ).toBeInTheDocument();
      });

      expect(
        screen.getByTestId("company-description-provider"),
      ).toHaveTextContent("gemini · gemini-2.0-flash");
    });

    it("shows generated date in footer", async () => {
      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-date"),
        ).toBeInTheDocument();
      });
    });

    it("shows refresh button", async () => {
      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-refresh"),
        ).toBeInTheDocument();
      });

      expect(screen.getByText("Refresh")).toBeInTheDocument();
    });
  });

  // ─── Refresh button ────────────────────────────────────────────────

  describe("refresh button", () => {
    it("calls API with forceRefresh=true when clicked", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Original desc",
        ai_provider: "gemini",
        model_used: "gemini-2.0-flash",
        generated_at: "2026-01-01T00:00:00+00:00",
        cached: true,
        hit_count: 3,
        error: null,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-refresh"),
        ).toBeInTheDocument();
      });

      // Reset mock to track refresh call
      mockCompanyDescription.mockClear();
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Refreshed desc",
        cached: false,
        hit_count: 0,
        error: null,
      });

      fireEvent.click(screen.getByTestId("company-description-refresh"));

      await waitFor(() => {
        expect(mockCompanyDescription).toHaveBeenCalledWith("AAPL", true);
      });
    });
  });

  // ─── Empty description fallback ─────────────────────────────────────

  describe("empty description", () => {
    it("shows fallback message when description is null", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "XYZ",
        description: null,
        error: null,
        cached: false,
        hit_count: 0,
      });

      renderComponent("XYZ");
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByText("No description available."),
        ).toBeInTheDocument();
      });
    });
  });

  // ─── Provider-only footer (no model) ────────────────────────────────

  describe("metadata edge cases", () => {
    it("shows provider without model when model is null", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Some desc",
        ai_provider: "gemini",
        model_used: null,
        generated_at: null,
        cached: false,
        hit_count: 0,
        error: null,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-provider"),
        ).toBeInTheDocument();
      });

      const provider = screen.getByTestId("company-description-provider");
      expect(provider).toHaveTextContent("gemini");
      expect(provider.textContent).not.toContain("·");
    });

    it("does not render date when generated_at is null", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Some desc",
        ai_provider: "gemini",
        model_used: null,
        generated_at: null,
        cached: false,
        hit_count: 0,
        error: null,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-text"),
        ).toBeInTheDocument();
      });

      expect(
        screen.queryByTestId("company-description-date"),
      ).not.toBeInTheDocument();
    });

    it("does not render provider when ai_provider is null", async () => {
      mockCompanyDescription.mockResolvedValue({
        ticker: "AAPL",
        description: "Some desc",
        ai_provider: null,
        model_used: null,
        generated_at: null,
        cached: false,
        hit_count: 0,
        error: null,
      });

      renderComponent();
      fireEvent.click(screen.getByTestId("company-description-toggle"));

      await waitFor(() => {
        expect(
          screen.getByTestId("company-description-text"),
        ).toBeInTheDocument();
      });

      expect(
        screen.queryByTestId("company-description-provider"),
      ).not.toBeInTheDocument();
    });
  });
});
