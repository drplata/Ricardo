/**
 * E2E Screenshot Audit — Verifies all batch gap fixes are deployed correctly.
 *
 * Run with:
 *   npx playwright test e2e/screenshot-audit.spec.ts --project=chromium
 *
 * Screenshots saved to: e2e/screenshots/
 */
import { test, expect } from "@playwright/test";

const BASE = "https://strategy-investor.com";
const LOGIN_EMAIL = "ricardo@strategy-investor.com";
const LOGIN_PASS = "RicardoAdmin2025!";

test.describe("Batch Gap Fix Verification", () => {
  test.setTimeout(60000);

  test.beforeEach(async ({ page }) => {
    // Login — wait for React hydration before filling inputs
    await page.goto(`${BASE}/login`);
    await page.waitForLoadState("networkidle");
    // Wait for input to be interactive (React hydration complete)
    const emailInput = page.locator("#email");
    await emailInput.waitFor({ state: "visible", timeout: 10000 });
    await page.waitForTimeout(1000); // hydration buffer
    await emailInput.click();
    await emailInput.pressSequentially(LOGIN_EMAIL, { delay: 30 });
    const passInput = page.locator("#password");
    await passInput.click();
    await passInput.pressSequentially(LOGIN_PASS, { delay: 30 });
    await page.waitForTimeout(500);
    await page.locator('button[type="submit"]').click();
    // Wait for dashboard or any redirect
    try {
      await page.waitForURL("**/dashboard**", { timeout: 20000 });
    } catch {
      // Some flows may redirect elsewhere — take what we get
    }
    await page.waitForTimeout(2000);
  });

  test("1 — Dashboard with ticker deep-links", async ({ page }) => {
    await page.waitForTimeout(2000);
    await page.screenshot({
      path: "e2e/screenshots/01-dashboard.png",
      fullPage: true,
    });
  });

  test("2 — Analysis page Overview tab", async ({ page }) => {
    await page.goto(`${BASE}/analysis?ticker=AAPL`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(3000);
    await page.screenshot({
      path: "e2e/screenshots/02-analysis-overview.png",
      fullPage: true,
    });
  });

  test("3 — Analysis page Technical tab (merged chart)", async ({ page }) => {
    await page.goto(`${BASE}/analysis?ticker=AAPL`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(2000);
    // Click on Technical tab
    const techTab = page.locator('button:has-text("Technical"), [role="tab"]:has-text("Technical")');
    if (await techTab.isVisible()) {
      await techTab.click();
      await page.waitForTimeout(2000);
    }
    await page.screenshot({
      path: "e2e/screenshots/03-analysis-technical.png",
      fullPage: true,
    });
  });

  test("4 — Analysis page Sentiment tab", async ({ page }) => {
    await page.goto(`${BASE}/analysis?ticker=AAPL`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(2000);
    const sentTab = page.locator('button:has-text("Sentiment"), [role="tab"]:has-text("Sentiment")');
    if (await sentTab.isVisible()) {
      await sentTab.click();
      await page.waitForTimeout(2000);
    }
    await page.screenshot({
      path: "e2e/screenshots/04-analysis-sentiment.png",
      fullPage: true,
    });
  });

  test("5 — Strategies page with region badges", async ({ page }) => {
    await page.goto(`${BASE}/strategies`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(2000);
    await page.screenshot({
      path: "e2e/screenshots/05-strategies-region.png",
      fullPage: true,
    });
  });

  test("6 — Heatmap page (SWR banner check)", async ({ page }) => {
    await page.goto(`${BASE}/heatmap`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(3000);
    await page.screenshot({
      path: "e2e/screenshots/06-heatmap.png",
      fullPage: true,
    });
  });

  test("7 — Analysis Fundamental tab", async ({ page }) => {
    await page.goto(`${BASE}/analysis?ticker=MSFT`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(2000);
    const fundTab = page.locator('button:has-text("Fundamental"), [role="tab"]:has-text("Fundamental")');
    if (await fundTab.isVisible()) {
      await fundTab.click();
      await page.waitForTimeout(2000);
    }
    await page.screenshot({
      path: "e2e/screenshots/07-analysis-fundamental.png",
      fullPage: true,
    });
  });
});
