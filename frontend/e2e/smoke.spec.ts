import { test, expect } from "@playwright/test";

/**
 * Smoke tests — critical user journeys that must never break.
 *
 * These verify the app loads and the most essential flows work.
 * They run against whatever baseURL is configured (local or staging).
 */

test.describe("Landing & Navigation", () => {
  // Clear project-level storageState — these tests verify unauthenticated behaviour
  test.use({ storageState: { cookies: [], origins: [] } });

  test("homepage loads with expected heading", async ({ page }) => {
    await page.goto("/");
    // The app should render without crashing
    await expect(page).toHaveTitle(/Strategy Investor|Investment/i);
  });

  test("login page is accessible", async ({ page }) => {
    await page.goto("/login");
    // Should show a login form or redirect
    const body = page.locator("body");
    await expect(body).toBeVisible();
    // Look for email/password inputs or login button
    const loginIndicator = page
      .locator('input[type="email"], input[type="password"], button:has-text("Log in"), button:has-text("Sign in")')
      .first();
    await expect(loginIndicator).toBeVisible({ timeout: 10_000 });
  });

  test("unauthenticated user cannot access dashboard", async ({ page }) => {
    await page.goto("/dashboard");
    // AuthGuard either redirects to /login or renders null (empty main)
    try {
      await page.waitForURL(/\/login/, { timeout: 5_000 });
    } catch {
      const mainContent = await page.locator("main").textContent().catch(() => "");
      const isEmptyMain = !mainContent || mainContent.trim().length === 0;
      const hasAuthGate = await page.locator('text=/log in|sign in|unauthorized/i').count();
      expect(isEmptyMain || hasAuthGate > 0, "Dashboard should require auth").toBeTruthy();
    }
  });
});

test.describe("API Health", () => {
  // Direct API calls need longer timeout — CI API server may be under load
  test.use({ actionTimeout: 30_000 });

  test("backend health endpoint responds", async ({ request }) => {
    const apiBase = process.env.E2E_API_URL || "http://localhost:8000";
    const response = await request.get(`${apiBase}/health`);
    expect(response.status()).toBe(200);
    const body = await response.json();
    expect(body.status).toBe("healthy");
  });

  test("metrics endpoint returns prometheus format", async ({ request }) => {
    const apiBase = process.env.E2E_API_URL || "http://localhost:8000";
    const response = await request.get(`${apiBase}/metrics`);
    if (response.status() === 404) {
      // Not exposed in production
      test.skip();
      return;
    }
    expect(response.status()).toBe(200);
    const text = await response.text();
    expect(text).toContain("http_requests_total");
  });
});

test.describe("Authentication Flow", () => {
  test.use({ actionTimeout: 30_000 });
  const apiBase = process.env.E2E_API_URL || "http://localhost:8000";

  test("login with invalid credentials returns 401", async ({ request }) => {
    const response = await request.post(`${apiBase}/api/v1/auth/login`, {
      data: {
        email: "nonexistent@test.com",
        password: "wrongpassword123",
      },
    });
    // Should be 401 or 422 (validation error)
    expect([401, 422]).toContain(response.status());
  });

  test("registration endpoint exists", async ({ request }) => {
    const response = await request.post(`${apiBase}/api/v1/auth/register`, {
      data: {
        email: "e2e-test@example.com",
        password: "TestPass123!@#",
        full_name: "E2E Test User",
      },
    });
    // Should be 201 (created) or 409 (already exists) — not 404/500
    expect([201, 409, 422]).toContain(response.status());
  });
});
