/**
 * Playwright globalSetup — runs once in the main process before any workers.
 *
 * 1. Logs in the E2E test user once via the API.
 * 2. Stores the JWT in process.env so workers inherit it (avoids rate-limits).
 * 3. Writes a Playwright storageState file so every test page starts with
 *    auth-storage already in localStorage — no addInitScript timing issues.
 */
import * as fs from "fs";
import * as path from "path";
import { request } from "@playwright/test";

const TOKEN_ENV_KEY = "__E2E_AUTH_TOKEN__";
const TOKEN_TIME_KEY = "__E2E_AUTH_TOKEN_TIME__";
const STORAGE_STATE_PATH = path.resolve(__dirname, ".auth/user.json");

export default async function globalSetup() {
  const email = process.env.E2E_USER_EMAIL;
  const password = process.env.E2E_USER_PASSWORD;
  const apiBase = process.env.E2E_API_URL || "http://localhost:8000";
  const appBase = process.env.E2E_BASE_URL || "http://localhost:3000";

  // Ensure the .auth directory and file always exist so storageState doesn't
  // throw even if credentials are missing or login fails.
  // Always pre-accept cookies so the consent banner never blocks interactions.
  fs.mkdirSync(path.dirname(STORAGE_STATE_PATH), { recursive: true });
  const baseConsent = JSON.stringify({
    necessary: true,
    analytics: false,
    timestamp: new Date().toISOString(),
  });
  const emptyState = JSON.stringify(
    {
      cookies: [],
      origins: [
        {
          origin: appBase,
          localStorage: [{ name: "cookie-consent", value: baseConsent }],
        },
      ],
    },
    null,
    2,
  );
  if (!fs.existsSync(STORAGE_STATE_PATH)) {
    fs.writeFileSync(STORAGE_STATE_PATH, emptyState);
  }

  if (!email || !password) {
    // Credentials not provided — skip pre-auth (each worker will handle it)
    return;
  }

  const apiContext = await request.newContext({ baseURL: apiBase });

  try {
    const loginRes = await apiContext.post("/api/v1/auth/login", {
      data: { email, password },
    });

    if (!loginRes.ok()) {
      const text = await loginRes.text();
      console.warn(`[globalSetup] Login failed (${loginRes.status()}): ${text}`);
      return; // emptyState file already written above
    }

    const body = await loginRes.json();
    if (!body.access_token) {
      console.warn("[globalSetup] Login response missing access_token");
      return;
    }

    const token: string = body.access_token;

    // 1. Cache token in process.env so getAuthToken() can reuse it
    process.env[TOKEN_ENV_KEY] = token;
    process.env[TOKEN_TIME_KEY] = String(Date.now());

    // 2. Write a Playwright storageState file.
    //    This pre-populates localStorage on every test page at the browser
    //    level — before any JavaScript runs — eliminating Zustand hydration
    //    race conditions that addInitScript couldn't reliably prevent.
    const authState = {
      state: {
        token,
        isAuthenticated: true,
        _hasHydrated: true,
        user: {
          email,
          full_name: process.env.E2E_USER_NAME || "E2E Tester",
          username: process.env.E2E_USER_USERNAME || "e2e_tester",
        },
      },
      version: 0,
    };

    // Pre-accept cookies so the consent banner never overlays page elements
    const cookieConsent = {
      necessary: true,
      analytics: false,
      timestamp: new Date().toISOString(),
    };

    const storageState = {
      cookies: [],
      origins: [
        {
          origin: appBase,
          localStorage: [
            {
              name: "auth-storage",
              value: JSON.stringify(authState),
            },
            {
              name: "cookie-consent",
              value: JSON.stringify(cookieConsent),
            },
          ],
        },
      ],
    };

    // (Directory already created above)
    fs.writeFileSync(STORAGE_STATE_PATH, JSON.stringify(storageState, null, 2));

    console.log(
      `[globalSetup] Auth token acquired and storage state written to ${STORAGE_STATE_PATH}`,
    );
  } finally {
    await apiContext.dispose();
  }
}
