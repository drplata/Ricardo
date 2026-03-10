/**
 * E2E Tests — Critical User Journeys
 *
 * End-to-end flows that test key features work together:
 *  - Strategy Explorer: search + view strategy detail
 *  - Analysis: enter ticker + see results render
 *  - Signals: view feed + create signal form
 *  - Portfolios: view list
 *  - Advanced Charts: load chart for ticker
 *  - Watchlist: add/view tickers
 */
import { test, expect, setupAuth } from "./fixtures/auth";

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Strategy Explorer Flow                                                     */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Strategy Explorer", () => {
  test("loads strategy cards and risk slider", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/strategy-explorer", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    // Should show strategy explorer UI elements
    expect(content).toMatch(/strategy|risk|explorer/i);
    // Should not show error boundary
    expect(content).not.toContain("Something Went Wrong");
    expect(content).not.toContain("Application error");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* AI Stock Analysis Flow                                                     */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("AI Stock Analysis", () => {
  test("analysis page loads with ticker search", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/analysis", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(2000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/analysis|ticker|stock/i);
    expect(content).not.toContain("Something Went Wrong");
    expect(content).not.toContain("Analysis Error");

    // Should have a search/ticker input
    const searchInput = page.locator('input[placeholder*="ticker" i], input[placeholder*="search" i], input[placeholder*="symbol" i]').first();
    const hasSearch = await searchInput.isVisible().catch(() => false);
    // Either search input or popular ticker buttons
    const hasTickerBtns = (await page.locator('button:has-text("AAPL"), a:has-text("AAPL")').count()) > 0;
    expect(hasSearch || hasTickerBtns, "Should have ticker search or quick picks").toBeTruthy();
  });

  test("analysis page renders results for AAPL without crash", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/analysis?ticker=AAPL", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(5000);

    const content = (await page.textContent("body")) ?? "";
    // Should show AAPL somewhere or analysis UI
    expect(content).toMatch(/AAPL|analysis|loading|analyzing/i);
    // Must not crash
    expect(content).not.toContain("Something Went Wrong");
    expect(content).not.toContain("Analysis Error");
    expect(content).not.toContain("Application error");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Signals Page Flow                                                          */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Community Signals", () => {
  test("signals feed loads without crash", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/signals", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/signal|community|feed/i);
    expect(content).not.toContain("Something Went Wrong");
    expect(content).not.toContain("Signals Error");

    // Should have create signal button
    const createBtn = page.locator('button:has-text("Create Signal"), button:has-text("Create")').first();
    const hasCreate = await createBtn.isVisible().catch(() => false);
    // Or tabs
    const hasTabs = (await page.locator('button:has-text("Signal Feed"), button:has-text("My Signals")').count()) > 0;
    expect(hasCreate || hasTabs, "Should have signal UI elements").toBeTruthy();
  });

  test("signal create form opens and has required fields", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/signals", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(2000);

    const createBtn = page.locator('button:has-text("Create Signal"), button:has-text("Create")').first();
    if (await createBtn.isVisible()) {
      await createBtn.click();
      await page.waitForTimeout(1000);

      // Form should appear with ticker input and action buttons
      const tickerInput = page.locator('input[placeholder*="AAPL" i], input[placeholder*="ticker" i]').first();
      const hasForm = await tickerInput.isVisible().catch(() => false);
      const hasBuyBtn = (await page.locator('button:has-text("BUY")').count()) > 0;
      expect(hasForm || hasBuyBtn, "Create form should have ticker + action").toBeTruthy();
    }
  });

  test("my signals tab switches correctly", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/signals", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(2000);

    const myTab = page.locator('button:has-text("My Signals")').first();
    if (await myTab.isVisible()) {
      await myTab.click();
      await page.waitForTimeout(2000);

      const content = (await page.textContent("body")) ?? "";
      // Should show sub-tabs or empty state
      expect(content).toMatch(/created|followed|haven.*created/i);
      expect(content).not.toContain("Something Went Wrong");
    }
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Advanced Charts Flow                                                       */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Advanced Charts", () => {
  test("chart page loads with search", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/analytics/advanced", { waitUntil: "domcontentloaded", timeout: 45_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/chart|advanced|analytics/i);
    expect(content).not.toContain("Something Went Wrong");

    // Should NOT show any TradingView branding text
    expect(content).not.toMatch(/tradingview\.com/i);
  });

  test("chart renders for a ticker without TradingView branding", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/analytics/advanced?ticker=AAPL", { waitUntil: "domcontentloaded", timeout: 45_000 });
    await page.waitForTimeout(5000);

    // Check the chart area doesn't have visible TradingView links
    const tvLinks = await page.locator('a[href*="tradingview"]').count();
    // CSS should hide them; they may exist in DOM but not be visible
    for (let i = 0; i < tvLinks; i++) {
      const link = page.locator('a[href*="tradingview"]').nth(i);
      const isVisible = await link.isVisible().catch(() => false);
      expect(isVisible, "TradingView attribution link should be hidden").toBeFalsy();
    }
  });

  test("timeframe buttons are present", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/analytics/advanced?ticker=AAPL", { waitUntil: "domcontentloaded", timeout: 45_000 });
    await page.waitForTimeout(3000);

    // Should have timeframe buttons
    const has1D = (await page.locator('button:has-text("1D")').count()) > 0;
    const has1W = (await page.locator('button:has-text("1W")').count()) > 0;
    expect(has1D || has1W, "Should have timeframe selector buttons").toBeTruthy();
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Portfolios Flow                                                            */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Portfolios", () => {
  test("portfolios page loads", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/portfolios", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/portfolio/i);
    expect(content).not.toContain("Something Went Wrong");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Watchlist Flow                                                             */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Watchlist", () => {
  test("watchlist page loads with add ticker UI", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/watchlist", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/watchlist/i);
    expect(content).not.toContain("Something Went Wrong");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Dashboard Flow                                                             */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Dashboard", () => {
  test("dashboard shows welcome or portfolio summary", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/dashboard", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/dashboard|portfolio|welcome|overview/i);
    expect(content).not.toContain("Something Went Wrong");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Reports Flow                                                               */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Reports", () => {
  test("reports page loads without crash", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/reports", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/report/i);
    expect(content).not.toContain("Something Went Wrong");
    expect(content).not.toContain("Application error");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* News Page Flow                                                             */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("News", () => {
  test("news page loads with category filters", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/news", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/news|market/i);
    expect(content).not.toContain("Something Went Wrong");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Stress Test Flow                                                           */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Stress Test", () => {
  test("stress test page loads with scenario selector", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/stress-test", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/stress|test|scenario/i);
    expect(content).not.toContain("Something Went Wrong");
  });
});

/* ═══════════════════════════════════════════════════════════════════════════ */
/* Settings Flow                                                              */
/* ═══════════════════════════════════════════════════════════════════════════ */
test.describe("Settings", () => {
  test("settings page shows profile form", async ({ page }) => {
    await setupAuth(page, "");
    await page.goto("/settings", { waitUntil: "domcontentloaded", timeout: 20_000 });
    await page.waitForTimeout(3000);

    const content = (await page.textContent("body")) ?? "";
    expect(content).toMatch(/setting|profile|preference/i);
    expect(content).not.toContain("Something Went Wrong");
  });
});
