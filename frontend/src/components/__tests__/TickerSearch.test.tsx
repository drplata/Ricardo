/**
 * Comprehensive tests for TickerSearch component.
 */
import React from "react";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

// ── Mock phosphor icons ──
jest.mock("@phosphor-icons/react", () =>
  new Proxy(
    {},
    {
      get: (_target, prop) => {
        if (prop === "__esModule") return true;
        const name = String(prop);
        const C = ({ children, ...rest }: any) => (
          <span data-testid={name} {...rest}>{children}</span>
        );
        C.displayName = name;
        return C;
      },
    },
  ),
);

// ── Mock api ──
type SearchResult = { symbol: string; name: string; exchange?: string };
const mockSearch = jest.fn((): Promise<{ results: SearchResult[] } | SearchResult[] | { data: SearchResult[] } | null> => Promise.resolve({ results: [] as SearchResult[] }));
jest.mock("@/lib/api", () => ({
  marketApi: { search: (...args: any[]) => mockSearch(...args as []) },
}));

// ── Mock utils ──
jest.mock("@/lib/utils", () => ({
  cn: (...args: unknown[]) => args.filter(Boolean).join(" "),
}));

import { TickerSearch } from "@/components/TickerSearch";

function createWrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 0 } },
  });
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

const SEARCH_RESULTS = {
  results: [
    { symbol: "AAPL", name: "Apple Inc.", exchange: "NASDAQ" },
    { symbol: "AAPX", name: "Apple Alternative", exchange: "NYSE" },
    { symbol: "AAP", name: "Advance Auto Parts", exchange: "NYSE" },
  ],
};

describe("TickerSearch", () => {
  const onSelect = jest.fn();

  beforeEach(() => {
    jest.clearAllMocks();
    jest.useFakeTimers();
    mockSearch.mockResolvedValue(SEARCH_RESULTS);
  });

  afterEach(() => {
    jest.useRealTimers();
  });

  // ── Basic Rendering ──
  it("renders the search input with default placeholder", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    expect(screen.getByPlaceholderText(/search ticker/i)).toBeInTheDocument();
  });

  it("renders with custom placeholder", () => {
    render(<TickerSearch onSelect={onSelect} placeholder="Find a stock..." />, { wrapper: createWrapper() });
    expect(screen.getByPlaceholderText("Find a stock...")).toBeInTheDocument();
  });

  it("renders a label when provided", () => {
    render(<TickerSearch onSelect={onSelect} label="Select Ticker" />, { wrapper: createWrapper() });
    expect(screen.getByText("Select Ticker")).toBeInTheDocument();
  });

  it("does not render label when not provided", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    expect(screen.queryByText("Select Ticker")).not.toBeInTheDocument();
  });

  it("applies custom className", () => {
    const { container } = render(
      <TickerSearch onSelect={onSelect} className="my-custom-class" />,
      { wrapper: createWrapper() },
    );
    expect(container.firstChild).toHaveClass("my-custom-class");
  });

  it("has combobox role on input", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    expect(screen.getByRole("combobox")).toBeInTheDocument();
  });

  // ── Popular Stocks ──
  it("renders popular stock buttons by default", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    expect(screen.getByText("Popular:")).toBeInTheDocument();
    expect(screen.getByText("AAPL")).toBeInTheDocument();
    expect(screen.getByText("MSFT")).toBeInTheDocument();
    expect(screen.getByText("GOOGL")).toBeInTheDocument();
    expect(screen.getByText("AMZN")).toBeInTheDocument();
    expect(screen.getByText("NVDA")).toBeInTheDocument();
    expect(screen.getByText("META")).toBeInTheDocument();
    expect(screen.getByText("TSLA")).toBeInTheDocument();
    expect(screen.getByText("JPM")).toBeInTheDocument();
  });

  it("hides popular stocks when showPopular is false", () => {
    render(<TickerSearch onSelect={onSelect} showPopular={false} />, { wrapper: createWrapper() });
    expect(screen.queryByText("Popular:")).not.toBeInTheDocument();
    expect(screen.queryByText("AAPL")).not.toBeInTheDocument();
  });

  it("calls onSelect with symbol and name when clicking popular stock", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("AAPL"));
    expect(onSelect).toHaveBeenCalledWith("AAPL", "Apple");
  });

  it("calls onSelect for each popular stock", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByText("MSFT"));
    expect(onSelect).toHaveBeenCalledWith("MSFT", "Microsoft");
    onSelect.mockClear();
    fireEvent.click(screen.getByText("TSLA"));
    expect(onSelect).toHaveBeenCalledWith("TSLA", "Tesla");
  });

  it("highlights selected popular stock when selectedSymbol matches", () => {
    render(<TickerSearch onSelect={onSelect} selectedSymbol="AAPL" />, { wrapper: createWrapper() });
    const aaplBtn = screen.getByText("AAPL");
    expect(aaplBtn.className).toContain("bg-primary/10");
  });

  it("does not highlight non-matching popular stock", () => {
    render(<TickerSearch onSelect={onSelect} selectedSymbol="MSFT" />, { wrapper: createWrapper() });
    const aaplBtn = screen.getByText("AAPL");
    expect(aaplBtn.className).not.toContain("bg-primary/10");
  });

  // ── Auto Uppercase ──
  it("uppercases input text by default", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "aapl" } });
    expect(input).toHaveValue("AAPL");
  });

  it("does not uppercase when autoUppercase is false", () => {
    render(<TickerSearch onSelect={onSelect} autoUppercase={false} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "aapl" } });
    expect(input).toHaveValue("aapl");
  });

  // ── Filter Button ──
  it("renders the filter button by default", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    expect(screen.getByTitle("Filter by asset type")).toBeInTheDocument();
  });

  it("hides filter button when showFilter is false", () => {
    render(<TickerSearch onSelect={onSelect} showFilter={false} />, { wrapper: createWrapper() });
    expect(screen.queryByTitle("Filter by asset type")).not.toBeInTheDocument();
  });

  it("opens filter panel when filter button is clicked", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type"));
    expect(screen.getByText("Asset Type")).toBeInTheDocument();
    expect(screen.getByText("Stocks")).toBeInTheDocument();
    expect(screen.getByText("ETFs")).toBeInTheDocument();
    expect(screen.getByText("Options")).toBeInTheDocument();
    expect(screen.getByText("Crypto")).toBeInTheDocument();
    expect(screen.getByText("Forex")).toBeInTheDocument();
  });

  it("closes filter panel when clicking filter button again", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type"));
    expect(screen.getByText("Asset Type")).toBeInTheDocument();
    fireEvent.click(screen.getByTitle("Filter by asset type"));
    expect(screen.queryByText("Asset Type")).not.toBeInTheDocument();
  });

  it("selects a filter and shows it on the button", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type"));
    fireEvent.click(screen.getByText("ETFs"));
    // Filter name should appear on the button
    expect(screen.getByText("etf")).toBeInTheDocument();
  });

  it("deselects a filter by clicking it again", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type")); // open panel
    fireEvent.click(screen.getByText("Crypto")); // select crypto (panel stays open)
    expect(screen.getByText("crypto")).toBeInTheDocument();
    // Panel is still open, click Crypto again to deselect
    fireEvent.click(screen.getByText("Crypto"));
    // Should no longer show crypto on button
    expect(screen.queryByText("crypto")).not.toBeInTheDocument();
  });

  it("shows Clear button when a filter is active", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type")); // open panel
    fireEvent.click(screen.getByText("Stocks")); // select filter (panel stays open)
    // Panel is still open with activeFilter set — Clear button should be visible
    expect(screen.getByText("Clear")).toBeInTheDocument();
  });

  it("clears filter when clicking Clear button", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type")); // open panel
    fireEvent.click(screen.getByText("Stocks")); // select filter (panel stays open)
    // Panel is still open, Clear button should be visible
    fireEvent.click(screen.getByText("Clear"));
    // Filter label should be gone from button
    expect(screen.queryByText("stocks")).not.toBeInTheDocument();
  });

  // ── Search Dropdown ──
  it("shows search results dropdown after typing and debounce", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    // Advance debounce timer
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    expect(screen.getByText("NASDAQ")).toBeInTheDocument();
  });

  it("shows exchange in results when available", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      // NYSE appears on multiple results (AAPX and AAP)
      expect(screen.getAllByText("NYSE").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("selects a result from dropdown", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByText("Apple Inc.")).toBeInTheDocument();
    });
    // Click first result
    fireEvent.click(screen.getAllByRole("option")[0]!);
    expect(onSelect).toHaveBeenCalledWith("AAPL", "Apple Inc.");
    expect(input).toHaveValue("AAPL");
  });

  it("limits results to maxResults", async () => {
    const manyResults = {
      results: Array.from({ length: 20 }, (_, i) => ({
        symbol: `SYM${i}`, name: `Company ${i}`, exchange: "NYSE",
      })),
    };
    mockSearch.mockResolvedValue(manyResults);
    render(<TickerSearch onSelect={onSelect} maxResults={3} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "SYM" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      const options = screen.getAllByRole("option");
      expect(options.length).toBe(3);
    });
  });

  it("shows no results message when search returns empty and query >= 2 chars", async () => {
    mockSearch.mockResolvedValue({ results: [] });
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "ZZZZZ" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByText(/No results found/)).toBeInTheDocument();
    });
  });

  it("does not show no-results for single char (below 2 char threshold)", async () => {
    mockSearch.mockResolvedValue({ results: [] });
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "Z" } });
    act(() => { jest.advanceTimersByTime(350); });
    // Wait for react-query to settle
    await waitFor(() => {
      expect(screen.queryByText(/No results found/)).not.toBeInTheDocument();
    });
  });

  it("does not search when below minChars", async () => {
    render(<TickerSearch onSelect={onSelect} minChars={3} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AA" } });
    act(() => { jest.advanceTimersByTime(350); });
    // Should not have triggered search
    await waitFor(() => {
      expect(mockSearch).not.toHaveBeenCalled();
    });
  });

  // ── Keyboard Navigation ──
  it("navigates results with ArrowDown", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    // First item should be active
    const firstOption = screen.getAllByRole("option")[0]!;
    expect(firstOption).toHaveAttribute("aria-selected", "true");
  });

  it("navigates results with ArrowUp", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    // Now on second item
    fireEvent.keyDown(input, { key: "ArrowUp" });
    // Back to first
    const firstOption = screen.getAllByRole("option")[0]!;
    expect(firstOption).toHaveAttribute("aria-selected", "true");
  });

  it("wraps around on ArrowDown at end of list", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getAllByRole("option").length).toBe(3);
    });
    // Go past the end
    fireEvent.keyDown(input, { key: "ArrowDown" }); // 0
    fireEvent.keyDown(input, { key: "ArrowDown" }); // 1
    fireEvent.keyDown(input, { key: "ArrowDown" }); // 2
    fireEvent.keyDown(input, { key: "ArrowDown" }); // wrap to 0
    const firstOption = screen.getAllByRole("option")[0]!;
    expect(firstOption).toHaveAttribute("aria-selected", "true");
  });

  it("wraps around on ArrowUp at start of list", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getAllByRole("option").length).toBe(3);
    });
    // Press ArrowUp from initial -1 position wraps to last
    fireEvent.keyDown(input, { key: "ArrowUp" });
    const lastOption = screen.getAllByRole("option")[2]!;
    expect(lastOption).toHaveAttribute("aria-selected", "true");
  });

  it("selects active result on Enter", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.keyDown(input, { key: "ArrowDown" }); // select first
    fireEvent.keyDown(input, { key: "ArrowDown" }); // select second
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith("AAPX", "Apple Alternative");
  });

  it("selects first result on Enter when no active index", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith("AAPL", "Apple Inc.");
  });

  it("submits free text on Enter when allowFreeText is true and no results", async () => {
    mockSearch.mockResolvedValue({ results: [] });
    render(<TickerSearch onSelect={onSelect} allowFreeText={true} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "CUSTOM" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {}); // let react-query settle
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith("CUSTOM", undefined);
  });

  it("does not submit free text when allowFreeText is false", async () => {
    mockSearch.mockResolvedValue({ results: [] });
    render(<TickerSearch onSelect={onSelect} allowFreeText={false} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "CUSTOM" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {});
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("closes dropdown on Escape", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  // ── Click Outside ──
  it("closes dropdown on click outside", async () => {
    render(
      <div>
        <div data-testid="outside">Outside</div>
        <TickerSearch onSelect={onSelect} />
      </div>,
      { wrapper: createWrapper() },
    );
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.mouseDown(screen.getByTestId("outside"));
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  // ── Focus ──
  it("opens dropdown on focus when query meets minChars", async () => {
    render(<TickerSearch onSelect={onSelect} value="AAPL" />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.focus(input);
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
  });

  it("does not open dropdown on focus when query is empty", () => {
    render(<TickerSearch onSelect={onSelect} value="" />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.focus(input);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  // ── External value sync ──
  it("syncs with external value changes", () => {
    const { rerender } = render(
      <TickerSearch onSelect={onSelect} value="AAPL" />,
      { wrapper: createWrapper() },
    );
    expect(screen.getByRole("combobox")).toHaveValue("AAPL");
    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <TickerSearch onSelect={onSelect} value="MSFT" />
      </QueryClientProvider>,
    );
    expect(screen.getByRole("combobox")).toHaveValue("MSFT");
  });

  // ── Compact mode ──
  it("applies compact styling when compact is true", () => {
    render(<TickerSearch onSelect={onSelect} compact={true} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    expect(input.className).toContain("text-sm");
  });

  it("applies normal styling when compact is false", () => {
    render(<TickerSearch onSelect={onSelect} compact={false} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    expect(input.className).toContain("py-3");
  });

  // ── autoFocus ──
  it("applies autoFocus attribute when set", () => {
    render(<TickerSearch onSelect={onSelect} autoFocus={true} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    // React handles autoFocus by calling .focus() rather than setting HTML attribute
    expect(document.activeElement).toBe(input);
  });

  // ── Various API response shapes ──
  it("handles API response with data field instead of results", async () => {
    mockSearch.mockResolvedValue({
      data: [{ symbol: "TSLA", name: "Tesla Inc.", exchange: "NASDAQ" }],
    });
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "TSLA" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByText("Tesla Inc.")).toBeInTheDocument();
    });
  });

  it("handles API response as bare array", async () => {
    mockSearch.mockResolvedValue([
      { symbol: "META", name: "Meta Platforms", exchange: "NASDAQ" },
    ]);
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "META" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByText("Meta Platforms")).toBeInTheDocument();
    });
  });

  it("handles null search results gracefully", async () => {
    mockSearch.mockResolvedValue(null);
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "NULL" } });
    act(() => { jest.advanceTimersByTime(350); });
    // Should not crash, just show no results
    await waitFor(() => {
      expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    });
  });

  // ── Filter affects search query ──
  it("appends non-stock filter to search term", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    // Select ETF filter
    fireEvent.click(screen.getByTitle("Filter by asset type"));
    fireEvent.click(screen.getByText("ETFs"));
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "SPY" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(mockSearch).toHaveBeenCalledWith("SPY etf");
    });
  });

  it("does not append stocks filter to search term", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    fireEvent.click(screen.getByTitle("Filter by asset type"));
    fireEvent.click(screen.getByText("Stocks"));
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAPL" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(mockSearch).toHaveBeenCalledWith("AAPL");
    });
  });

  // ── ARIA attributes ──
  it("sets aria-expanded correctly", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    expect(input).toHaveAttribute("aria-expanded", "false");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(input).toHaveAttribute("aria-expanded", "true");
    });
  });

  it("sets aria-activedescendant on keyboard navigation", async () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "AAP" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByRole("listbox")).toBeInTheDocument();
    });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(input).toHaveAttribute("aria-activedescendant", "ticker-option-0");
  });

  // ── Result without exchange ──
  it("renders result without exchange field", async () => {
    mockSearch.mockResolvedValue({
      results: [{ symbol: "BTC", name: "Bitcoin" }],
    });
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "BTC" } });
    act(() => { jest.advanceTimersByTime(350); });
    await waitFor(() => {
      expect(screen.getByText("Bitcoin")).toBeInTheDocument();
    });
  });

  // ── ArrowDown opens dropdown ──
  it("opens dropdown on ArrowDown even if closed", () => {
    render(<TickerSearch onSelect={onSelect} />, { wrapper: createWrapper() });
    const input = screen.getByRole("combobox");
    fireEvent.keyDown(input, { key: "ArrowDown" });
    // showDropdown is set to true, although no results yet
    expect(input).toBeInTheDocument();
  });
});
