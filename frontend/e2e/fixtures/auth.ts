/**
 * Auth fixture — provides an authenticated page context for E2E tests.
 *
 * Strategy:
 * - globalSetup (global-setup.ts) logs in ONCE via the API before any workers
 *   spawn, writes a Playwright storageState file (e2e/.auth/user.json) that
 *   contains auth-storage in localStorage with the JWT and isAuthenticated:true.
 * - playwright.config.ts points the chromium project at that storageState so
 *   every new browser context starts with auth already in localStorage.
 * - setupAuth() does a brief warmup navigation to let Zustand's persist
 *   middleware finish its async onRehydrateStorage callback before the test
 *   navigates to a protected route.
 *
 * Uses the real backend API (POST /api/v1/auth/login).
 * Credentials are read from env vars or fall back to defaults.
 */
import { test as base, expect, type APIRequestContext, type Page } from "@playwright/test";

export const API_BASE = process.env.E2E_API_URL || "http://localhost:8000";

if (!process.env.E2E_USER_EMAIL || !process.env.E2E_USER_PASSWORD) {
  throw new Error(
    "E2E_USER_EMAIL and E2E_USER_PASSWORD must be set. " +
    "Create frontend/.env.local (gitignored) or export them in your shell."
  );
}

export const TEST_USER = {
  email: process.env.E2E_USER_EMAIL,
  password: process.env.E2E_USER_PASSWORD,
  full_name: process.env.E2E_USER_NAME || "Ricardo",
  username: process.env.E2E_USER_USERNAME || "ricardo",
};

/**
 * Token cached in process.env so it persists across module re-evaluations
 * and across worker retries (globalSetup sets this before workers spawn,
 * so all workers inherit it without making additional login requests).
 * Production rate-limits auth to 5 req/min — caching avoids 429 errors.
 */
const TOKEN_ENV_KEY = "__E2E_AUTH_TOKEN__";
const TOKEN_TIME_KEY = "__E2E_AUTH_TOKEN_TIME__";
const TOKEN_TTL = 60 * 60 * 1000; // 60 minutes

/** Obtain a JWT access token for the test user via login (cached). */
export async function getAuthToken(request: APIRequestContext): Promise<string> {
  const cached = process.env[TOKEN_ENV_KEY];
  const cacheTime = parseInt(process.env[TOKEN_TIME_KEY] ?? "0", 10);

  if (cached && Date.now() - cacheTime < TOKEN_TTL) {
    return cached;
  }

  const loginRes = await request.post(`${API_BASE}/api/v1/auth/login`, {
    data: {
      email: TEST_USER.email,
      password: TEST_USER.password,
    },
  });

  expect(loginRes.status(), `Login failed with ${loginRes.status()}: ${await loginRes.text()}`).toBe(200);
  const body = await loginRes.json();
  expect(body.access_token).toBeTruthy();

  process.env[TOKEN_ENV_KEY] = body.access_token;
  process.env[TOKEN_TIME_KEY] = String(Date.now());
  return body.access_token as string;
}

/* ── Extended test fixture ─────────────────────────────────────────────── */

type AuthFixtures = {
  /** JWT access token */
  authToken: string;
};

export const test = base.extend<AuthFixtures>({
  authToken: async ({ request }, use) => {
    const token = await getAuthToken(request);
    await use(token);
  },
});

/**
 * Warm up an already-authenticated Playwright page.
 *
 * Because playwright.config.ts sets storageState = "e2e/.auth/user.json",
 * every page context already has auth-storage in localStorage before any
 * JavaScript runs. This function simply navigates to the app root and waits
 * for Zustand's async onRehydrateStorage to complete so that _hasHydrated
 * is true before the test navigates to a protected route.
 *
 * The token parameter is kept for API-level tests that still need it but is
 * no longer used to inject localStorage.
 */
export async function setupAuth(page: Page, _token: string) {
  const BASE_URL = process.env.E2E_BASE_URL || "http://localhost:3000";

  // Navigate to a non-protected page so Zustand can hydrate from the
  // already-present localStorage before the test goes to a protected route.
  await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });

  // Debug: log what localStorage contains after the first navigation.
  const lsValue = await page.evaluate(() => localStorage.getItem("auth-storage"));
  if (!lsValue) {
    // storageState didn't populate localStorage — reinject it manually.
    const tokenInEnv = process.env["__E2E_AUTH_TOKEN__"] || _token;
    await page.evaluate(
      ({ t, email, fullName, username }) => {
        localStorage.setItem(
          "auth-storage",
          JSON.stringify({
            state: {
              token: t,
              isAuthenticated: true,
              _hasHydrated: true,
              refreshToken: null,
              user: { email, full_name: fullName, username },
            },
            version: 0,
          }),
        );
      },
      {
        t: tokenInEnv,
        email: process.env.E2E_USER_EMAIL || "",
        fullName: process.env.E2E_USER_NAME || "E2E Tester",
        username: process.env.E2E_USER_USERNAME || "e2e_tester",
      },
    );
    // Reload so Zustand picks up the freshly injected localStorage.
    await page.reload({ waitUntil: "domcontentloaded" });
    console.warn("[setupAuth] storageState was empty — reinjected and reloaded");
  }

  // Give Zustand time to finish async rehydration from localStorage.
  await page.waitForTimeout(1500);
}

export { expect } from "@playwright/test";
