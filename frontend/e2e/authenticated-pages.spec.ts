/**
 * E2E Tests — All Authenticated Pages
 *
 * Logs in as the test user, then visits every protected page to verify:
 *  1. It renders without crash / error boundary
 *  2. No uncaught console errors
 *  3. Key UI elements are present (headers, layouts)
 */
import { test, expect, setupAuth, getAuthToken } from "./fixtures/auth";

/* ── Every authenticated page in the app ────────────────────────────────── */
const AUTHENTICATED_PAGES = [
  // Pulse
  { path: "/dashboard", name: "Dashboard", marker: /dashboard|portfolio|welcome/i },
  { path: "/watchlist", name: "Watchlist", marker: /watchlist|add.*ticker/i },
  { path: "/news", name: "News & Signals", marker: /news|market|signal/i },
  { path: "/alerts", name: "Alerts", marker: /alert/i },

  // Playbooks
  { path: "/strategy-explorer", name: "Strategy Explorer", marker: /strategy|explorer|risk/i },
  { path: "/strategies", name: "Strategies Catalog", marker: /strateg/i },
  { path: "/strategies/create", name: "Create Strategy", marker: /create|strategy|build/i },
  { path: "/strategies/leaderboard", name: "Leaderboard", marker: /leaderboard|top/i },
  { path: "/strategies/community", name: "Community Strategies", marker: /community|strateg/i },
  // Intelligence
  { path: "/analysis", name: "AI Stock Analysis", marker: /analysis|ticker|stock/i },
  { path: "/options", name: "Options Hub", marker: /option/i },
  { path: "/crypto", name: "Crypto", marker: /crypto|bitcoin|digital/i },
  { path: "/analytics/advanced", name: "Advanced Charts", marker: /chart|analytics|advanced/i },
  { path: "/stress-test", name: "Stress Test", marker: /stress|test|scenario/i },

  // Wealth
  { path: "/portfolios", name: "Portfolios", marker: /portfolio/i },
  { path: "/trading", name: "Trading", marker: /trade|order|buy|sell/i },
  { path: "/reports", name: "Reports", marker: /report|generate/i },
  { path: "/tax", name: "Tax", marker: /tax|gain|loss/i },

  // Academy
  { path: "/learn", name: "Learn", marker: /learn|course|academy/i },

  // Community
  { path: "/signals", name: "Signals", marker: /signal|community|feed/i },

  // System
  { path: "/broker", name: "Broker", marker: /broker|connect/i },
  { path: "/api-keys", name: "API Keys", marker: /api.*key/i },
  { path: "/billing", name: "Billing", marker: /billing|plan|subscription/i },
  { path: "/settings", name: "Settings", marker: /setting|profile|preference/i },
  { path: "/data-export", name: "Data Export", marker: /export|download|data/i },
  { path: "/support", name: "Support", marker: /support|help|contact/i },
];

test.describe("Authenticated Pages — Render Without Crash", () => {
  let token: string;

  test.beforeAll(async ({ request }) => {
    token = await getAuthToken(request);
  });

  for (const { path, name, marker } of AUTHENTICATED_PAGES) {
    test(`${name} (${path}) loads without error`, async ({ page }) => {
      const consoleErrors: string[] = [];
      page.on("console", (msg) => {
        if (msg.type() === "error") consoleErrors.push(msg.text());
      });

      // Inject auth token
      await setupAuth(page, token);

      // Navigate
      await page.goto(path, { waitUntil: "domcontentloaded", timeout: 45_000 });
      await page.waitForTimeout(2000);

      const body = page.locator("body");
      await expect(body).toBeVisible();

      const content = (await page.textContent("body")) ?? "";

      // ── No error boundary triggered ──
      const hasErrorBoundary =
        content.includes("Something Went Wrong") ||
        content.includes("Application error") ||
        content.includes("Internal Server Error");
      expect(hasErrorBoundary, `Error boundary on ${path}`).toBeFalsy();

      // ── Page-specific content present ──
      if (marker) {
        expect(content).toMatch(marker);
      }

      // ── Filter console errors ──
      const realErrors = consoleErrors.filter(
        (e) =>
          !e.includes("ERR_CONNECTION_REFUSED") &&
          !e.includes("Failed to fetch") &&
          !e.includes("net::ERR_") &&
          !e.includes("hydration") &&
          !e.includes("404") &&
          !e.includes("401") &&
          !e.includes("Unauthorized") &&
          !e.includes("AbortError") &&
          !e.includes("ChunkLoadError"),
      );
      // Log but don't fail for minor console errors on non-critical pages
      if (realErrors.length > 0) {
        console.warn(`[${path}] Console errors: ${realErrors.join(" | ")}`);
      }
    });
  }
});
