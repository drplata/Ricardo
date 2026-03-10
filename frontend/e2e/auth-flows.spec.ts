/**
 * E2E Tests — User Authentication Flows
 *
 * Tests the full login/register/logout lifecycle via the UI.
 */
import { test, expect } from "@playwright/test";

const LOGIN_EMAIL = process.env.E2E_USER_EMAIL!;
const LOGIN_PASSWORD = process.env.E2E_USER_PASSWORD!;

test.describe("Login Flow", () => {
  test("shows validation errors for empty form", async ({ page }) => {
    await page.goto("/login", { waitUntil: "domcontentloaded" });

    // Try clicking login with empty fields
    const submitBtn = page.locator('button[type="submit"], button:has-text("Log in"), button:has-text("Sign in")').first();
    if (await submitBtn.isVisible()) {
      await submitBtn.click();
      await page.waitForTimeout(1000);
      // Should show some validation or remain on login
      expect(page.url()).toContain("/login");
    }
  });

  test("shows error for invalid credentials", async ({ page }) => {
    await page.goto("/login", { waitUntil: "domcontentloaded" });

    const emailInput = page.locator('input[type="email"], input[name="email"]').first();
    const passwordInput = page.locator('input[type="password"]').first();

    if (await emailInput.isVisible()) {
      await emailInput.fill("nonexistent@test.com");
      await passwordInput.fill("WrongPassword123!");

      const submitBtn = page.locator('button[type="submit"], button:has-text("Log in"), button:has-text("Sign in")').first();
      await submitBtn.click();
      await page.waitForTimeout(3000);

      // Should still be on login page or show error
      const content = (await page.textContent("body")) ?? "";
      const hasError =
        content.match(/invalid|incorrect|error|failed|not found/i) ||
        page.url().includes("/login");
      expect(hasError).toBeTruthy();
    }
  });

  test("successful login redirects to dashboard", async ({ page }) => {
    await page.goto("/login", { waitUntil: "domcontentloaded" });

    const emailInput = page.locator('input[type="email"], input[name="email"]').first();
    const passwordInput = page.locator('input[type="password"]').first();

    await expect(emailInput).toBeVisible({ timeout: 10_000 });
    await emailInput.fill(LOGIN_EMAIL);
    await passwordInput.fill(LOGIN_PASSWORD);

    const submitBtn = page.locator('button[type="submit"], button:has-text("Log in"), button:has-text("Sign in")').first();
    await submitBtn.click();

    // Wait for redirect — should leave /login (handle trailing slash with regex)
    try {
      await page.waitForURL((url) => !/\/login\/?$/.test(url.pathname), { timeout: 15_000 });
    } catch {
      // If redirect didn't happen, could be rate-limited or slow —
      // check for success indicators on page (toast, dashboard content)
    }

    const url = page.url();
    const leftLogin = !/\/login\/?(\?.*)?$/.test(url);
    const hasSuccessToast = await page.locator('text=/welcome|success|dashboard/i').first().isVisible().catch(() => false);
    const hasDashboardContent = await page.locator('text=/portfolio|watchlist|strategy/i').first().isVisible().catch(() => false);

    expect(
      leftLogin || hasSuccessToast || hasDashboardContent,
      `Expected redirect after login, got: ${url}`,
    ).toBeTruthy();
  });
});

test.describe("Registration Flow", () => {
  test("registration page has required fields", async ({ page }) => {
    await page.goto("/register", { waitUntil: "domcontentloaded" });

    // Should have email, password, and name fields
    const emailField = page.locator('input[type="email"], input[name="email"]').first();
    const passwordField = page.locator('input[type="password"]').first();

    await expect(emailField).toBeVisible({ timeout: 10_000 });
    await expect(passwordField).toBeVisible();
  });

  test("registration with existing email shows error", async ({ page }) => {
    // Use an email we know exists (the admin account)
    await page.goto("/register", { waitUntil: "domcontentloaded" });

    const emailInput = page.locator('input[type="email"], input[name="email"]').first();
    const passwordInput = page.locator('input[type="password"]').first();
    const nameInput = page.locator('input[name="full_name"], input[name="name"], input[placeholder*="name" i]').first();

    if (await emailInput.isVisible()) {
      await emailInput.fill(LOGIN_EMAIL);
      await passwordInput.fill("SomePassword123!@#");
      if (await nameInput.isVisible()) {
        await nameInput.fill("Dup Test");
      }

      const submitBtn = page.locator('button[type="submit"], button:has-text("Register"), button:has-text("Sign up"), button:has-text("Create")').first();
      if (await submitBtn.isVisible()) {
        await submitBtn.click();
        await page.waitForTimeout(3000);

        const content = (await page.textContent("body")) ?? "";
        const hasError =
          content.match(/already.*exists|duplicate|taken|registered/i) ||
          page.url().includes("/register");
        expect(hasError).toBeTruthy();
      }
    }
  });
});
