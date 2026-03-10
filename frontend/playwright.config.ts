import { defineConfig, devices } from "@playwright/test";
import dotenv from "dotenv";
import path from "path";

// Load .env.local for local E2E credentials (gitignored)
dotenv.config({ path: path.resolve(__dirname, ".env.local") });

/**
 * Playwright E2E Configuration
 *
 * Critical path smoke tests for Strategy Investor.
 *
 * Local:  npx playwright test  (starts dev server automatically)
 * CI:     npm run e2e:ci        (serves pre-built static export from out/)
 */
export default defineConfig({
  testDir: "./e2e",
  testIgnore: ["**/production-audit*", "**/screenshot-audit*"],
  globalSetup: require.resolve("./e2e/global-setup"),
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: process.env.CI ? "github" : "html",
  timeout: 45_000,

  use: {
    baseURL: process.env.E2E_BASE_URL || "http://localhost:3000",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    actionTimeout: 10_000,
  },

  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        // Pre-load auth localStorage so every test page starts authenticated.
        // Written by globalSetup after a single API login — avoids Zustand
        // hydration race conditions that addInitScript could not reliably fix.
        storageState: "e2e/.auth/user.json",
      },
    },
  ],

  webServer: {
    command: process.env.CI
      ? "npx serve out -l 3000"    // Serve pre-built static export in CI
      : "npm run dev",             // Start Next.js dev server locally
    url: "http://localhost:3000",
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
});
