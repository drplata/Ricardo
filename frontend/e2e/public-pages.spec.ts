/**
 * E2E Tests — All Public Pages
 *
 * Verifies that every public/unauthenticated page loads without crashing.
 */
import { test, expect } from "@playwright/test";

const PUBLIC_PAGES = [
  { path: "/", name: "Landing Page" },
  { path: "/login", name: "Login" },
  { path: "/register", name: "Register" },
  { path: "/forgot-password", name: "Forgot Password" },
  { path: "/pricing", name: "Pricing" },
  { path: "/features", name: "Features" },
  { path: "/docs", name: "Docs" },
  { path: "/disclaimer", name: "Disclaimer" },
  { path: "/terms", name: "Terms" },
  { path: "/privacy", name: "Privacy" },
  { path: "/strategies", name: "Strategies Catalog" },
];

test.describe("Public Pages — Load Without Crash", () => {
  for (const { path, name } of PUBLIC_PAGES) {
    test(`${name} (${path}) renders without error`, async ({ page }) => {
      const consoleErrors: string[] = [];
      page.on("console", (msg) => {
        if (msg.type() === "error") consoleErrors.push(msg.text());
      });

      const response = await page.goto(path, { waitUntil: "domcontentloaded", timeout: 15_000 });
      // Should not 500
      expect(response?.status()).not.toBe(500);

      const body = page.locator("body");
      await expect(body).toBeVisible();

      // No error boundary triggered
      const content = await page.textContent("body");
      expect(content).not.toContain("Application error");
      expect(content).not.toContain("Internal Server Error");
      expect(content).not.toContain("Something Went Wrong");

      // Filter out benign network errors (API not reachable in static export)
      const realErrors = consoleErrors.filter(
        (e) =>
          !e.includes("ERR_CONNECTION_REFUSED") &&
          !e.includes("Failed to fetch") &&
          !e.includes("net::ERR_") &&
          !e.includes("hydration") &&
          !e.includes("404"),
      );
      expect(realErrors, `Console errors on ${path}: ${realErrors.join(", ")}`).toHaveLength(0);
    });
  }
});

test.describe("Auth Gate — Unauthenticated Redirects", () => {
  // Clear project-level storageState so these tests run unauthenticated
  test.use({ storageState: { cookies: [], origins: [] } });

  const PROTECTED_PAGES = [
    "/dashboard",
    "/watchlist",
    "/analysis",
    "/portfolios",
    "/trading",
    "/settings",
    "/billing",
    "/reports",
    "/admin",
  ];

  for (const path of PROTECTED_PAGES) {
    test(`${path} redirects to login or shows auth gate`, async ({ page }) => {
      await page.goto(path, { waitUntil: "domcontentloaded", timeout: 30_000 });

      // Wait for client-side AuthGuard to hydrate and redirect
      // The AuthGuard either: (a) pushes to /login, (b) shows gate text, or (c) renders null (empty main)
      try {
        await page.waitForURL(/\/(login|register)/, { timeout: 5_000 });
      } catch {
        // Didn't redirect — check for auth gate text or empty main (AuthGuard returning null)
        const hasGate = (await page.locator("text=/log in|sign in|sign up|create.*account/i").count()) > 0;
        const mainContent = await page.locator("main").textContent().catch(() => "");
        const isEmptyMain = !mainContent || mainContent.trim().length === 0;
        expect(
          hasGate || isEmptyMain,
          `${path} should require auth (no redirect, no gate text, and main has content)`,
        ).toBeTruthy();
      }
    });
  }
});
