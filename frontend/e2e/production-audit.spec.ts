/**
 * Production Site Audit — Comprehensive E2E Test
 *
 * Systematically visits every page on the live site, clicks interactive
 * elements, and reports:
 *   - Console errors (JS crashes, unhandled rejections)
 *   - Network failures (4xx/5xx, failed fetches)
 *   - Broken images
 *   - Error boundaries / crash text
 *   - Layout overflow (horizontal scroll)
 *   - Missing page content (empty pages)
 *
 * Run against production:
 *   E2E_BASE_URL=https://strategy-investor.com \
 *   E2E_API_URL=https://api.strategy-investor.com \
 *   npx playwright test e2e/production-audit.spec.ts --reporter=html
 *
 * Screenshots are saved to e2e/screenshots/production-audit/
 */
import { test, expect } from "@playwright/test";
import * as fs from "fs";
import * as path from "path";

/* ── Configuration ─────────────────────────────────────────────────────── */

const BASE_URL =
  process.env.E2E_BASE_URL || "https://strategy-investor.com";
const API_URL =
  process.env.E2E_API_URL || "https://api.strategy-investor.com";

const SCREENSHOT_DIR = path.resolve(__dirname, "screenshots/production-audit");

// Ensure screenshot dir exists
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

/* ── Helpers ───────────────────────────────────────────────────────────── */

interface PageIssue {
  type:
    | "console_error"
    | "network_error"
    | "broken_image"
    | "error_boundary"
    | "overflow"
    | "empty_page"
    | "missing_marker"
    | "interaction_error";
  detail: string;
}

/** Benign console messages to filter out */
const IGNORED_CONSOLE_PATTERNS = [
  "ERR_CONNECTION_REFUSED",
  "Failed to fetch",
  "net::ERR_",
  "hydration",
  "ChunkLoadError",
  "AbortError",
  "Download the React DevTools",
  "favicon",
  "service-worker",
  "workbox",
  "manifest.json",
  "Refused to execute inline script",
  "Content Security Policy",
  "third-party cookie",
  "SharedArrayBuffer",
];

/** Network errors that are benign */
const IGNORED_NETWORK_PATTERNS = [
  "favicon.ico",
  "service-worker",
  "manifest.json",
  "workbox",
  "_next/static",
  "sentry",
  "analytics",
  "gtag",
  "google-analytics",
];

function sanitizeFilename(name: string): string {
  return name.replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 80);
}

/* ── Page Definitions ──────────────────────────────────────────────────── */

const PUBLIC_PAGES = [
  { path: "/", name: "Landing Page", marker: /strategy|invest|portfolio/i },
  { path: "/login/", name: "Login", marker: /log.?in|email|password/i },
  { path: "/register/", name: "Register", marker: /register|sign.?up|create/i },
  { path: "/forgot-password/", name: "Forgot Password", marker: /forgot|reset|email/i },
  { path: "/pricing/", name: "Pricing", marker: /pricing|plan|free|starter/i },
  { path: "/features/", name: "Features", marker: /feature|capability/i },
  { path: "/docs/", name: "Documentation", marker: /doc|api|guide/i },
  { path: "/disclaimer/", name: "Disclaimer", marker: /disclaimer|risk|warning/i },
  { path: "/terms/", name: "Terms", marker: /terms|service|agreement/i },
  { path: "/privacy/", name: "Privacy", marker: /privacy|data|policy/i },
  { path: "/strategies/", name: "Strategies Catalog", marker: /strateg/i },
  { path: "/learn/", name: "Learn", marker: /learn|course|academy|education/i },
  { path: "/support/", name: "Support", marker: /support|help|contact/i },
];

const AUTHENTICATED_PAGES = [
  { path: "/dashboard/", name: "Dashboard", marker: /dashboard|portfolio|welcome|overview/i },
  { path: "/watchlist/", name: "Watchlist", marker: /watchlist|ticker|watch/i },
  { path: "/news/", name: "News", marker: /news|market|signal|headline/i },
  { path: "/alerts/", name: "Alerts", marker: /alert/i },
  { path: "/strategy-explorer/", name: "Strategy Explorer", marker: /strategy|explorer|risk/i },
  { path: "/strategies/create/", name: "Create Strategy", marker: /create|strategy|build|custom/i },
  { path: "/strategies/leaderboard/", name: "Leaderboard", marker: /leaderboard|top|rank/i },
  { path: "/strategies/community/", name: "Community", marker: /community|strateg/i },
  { path: "/analysis/", name: "AI Analysis", marker: /analysis|ticker|stock|symbol/i },
  { path: "/options/", name: "Options", marker: /option/i },
  { path: "/crypto/", name: "Crypto", marker: /crypto|bitcoin|digital/i },
  { path: "/crypto/recommendations/", name: "Crypto Recs", marker: /crypto|recommend/i },
  { path: "/analytics/advanced/", name: "Advanced Charts", marker: /chart|analytics|advanced/i },
  { path: "/stress-test/", name: "Stress Test", marker: /stress|test|scenario/i },
  { path: "/portfolios/", name: "Portfolios", marker: /portfolio/i },
  { path: "/portfolios/new/", name: "New Portfolio", marker: /portfolio|create|new/i },
  { path: "/portfolios/compare/", name: "Compare Portfolios", marker: /compare|portfolio/i },
  { path: "/trading/", name: "Trading", marker: /trade|order|buy|sell|paper/i },
  { path: "/reports/", name: "Reports", marker: /report|generate/i },
  { path: "/tax/", name: "Tax", marker: /tax|gain|loss/i },
  { path: "/signals/", name: "Signals", marker: /signal/i },
  { path: "/broker/", name: "Broker", marker: /broker|connect/i },
  { path: "/api-keys/", name: "API Keys", marker: /api.*key/i },
  { path: "/billing/", name: "Billing", marker: /billing|plan|subscription/i },
  { path: "/settings/", name: "Settings", marker: /setting|profile|preference/i },
  { path: "/data-export/", name: "Data Export", marker: /export|download|data/i },
  { path: "/risk-assessment/", name: "Risk Assessment", marker: /risk|assessment|questionnaire/i },
];

/* ── Core audit function ───────────────────────────────────────────────── */

async function auditPage(
  page: import("@playwright/test").Page,
  url: string,
  pageName: string,
  marker?: RegExp,
): Promise<PageIssue[]> {
  const issues: PageIssue[] = [];
  const consoleErrors: string[] = [];
  const networkErrors: string[] = [];

  // Collect console errors
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      const isIgnored = IGNORED_CONSOLE_PATTERNS.some((p) =>
        text.toLowerCase().includes(p.toLowerCase()),
      );
      if (!isIgnored) {
        consoleErrors.push(text.slice(0, 300));
      }
    }
  });

  // Collect network failures
  page.on("response", (response) => {
    const status = response.status();
    const url = response.url();
    if (status >= 400 && status !== 401 && status !== 403) {
      const isIgnored = IGNORED_NETWORK_PATTERNS.some((p) =>
        url.toLowerCase().includes(p.toLowerCase()),
      );
      if (!isIgnored) {
        networkErrors.push(`${status} ${url.slice(0, 200)}`);
      }
    }
  });

  // Navigate
  try {
    const response = await page.goto(url, {
      waitUntil: "domcontentloaded",
      timeout: 30_000,
    });

    if (response && response.status() >= 500) {
      issues.push({
        type: "network_error",
        detail: `Page returned HTTP ${response.status()}`,
      });
    }
  } catch (navErr: unknown) {
    issues.push({
      type: "network_error",
      detail: `Navigation failed: ${navErr instanceof Error ? navErr.message : String(navErr)}`,
    });
    return issues;
  }

  // Wait for dynamic content to load
  await page.waitForTimeout(3000);

  // Wait for any loading spinners to disappear
  try {
    await page.waitForSelector('[class*="spinner"], [class*="loading"], [class*="skeleton"]', {
      state: "hidden",
      timeout: 10_000,
    });
  } catch {
    // No spinners found or they didn't disappear — continue
  }

  // Get page content
  const bodyText = (await page.textContent("body")) ?? "";

  // Check for error boundaries
  const errorPatterns = [
    "Something Went Wrong",
    "Application error",
    "Internal Server Error",
    "Unhandled Runtime Error",
    "Error: ",
    "$Sreact.fragment",
    "Unexpected token",
  ];
  for (const pattern of errorPatterns) {
    if (bodyText.includes(pattern)) {
      issues.push({
        type: "error_boundary",
        detail: `Found "${pattern}" on page`,
      });
    }
  }

  // Check for empty/blank pages
  const mainContent = await page.locator("main").textContent().catch(() => bodyText);
  const trimmed = (mainContent ?? "").replace(/\s+/g, " ").trim();
  if (trimmed.length < 20) {
    issues.push({
      type: "empty_page",
      detail: `Page appears empty (main content: "${trimmed.slice(0, 50)}")`,
    });
  }

  // Check page marker
  if (marker && !marker.test(bodyText)) {
    issues.push({
      type: "missing_marker",
      detail: `Expected content matching ${marker} not found`,
    });
  }

  // Check for broken images
  const brokenImages = await page.evaluate(() => {
    const imgs = document.querySelectorAll("img");
    const broken: string[] = [];
    imgs.forEach((img) => {
      if (img.naturalWidth === 0 && img.src && !img.src.includes("data:")) {
        broken.push(img.src.slice(0, 200));
      }
    });
    return broken;
  });
  for (const src of brokenImages) {
    issues.push({ type: "broken_image", detail: `Broken image: ${src}` });
  }

  // Check for horizontal overflow
  const hasOverflow = await page.evaluate(() => {
    return document.documentElement.scrollWidth > document.documentElement.clientWidth;
  });
  if (hasOverflow) {
    issues.push({
      type: "overflow",
      detail: `Horizontal overflow detected (scrollWidth > clientWidth)`,
    });
  }

  // Collect console errors
  for (const err of consoleErrors) {
    issues.push({ type: "console_error", detail: err });
  }

  // Collect network errors
  for (const err of networkErrors) {
    issues.push({ type: "network_error", detail: err });
  }

  // Take screenshot
  const screenshotName = sanitizeFilename(pageName);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, `${screenshotName}.png`),
    fullPage: true,
  });

  return issues;
}

/* ── Click audit: find and click all interactive elements ──────────────── */

async function auditInteractiveElements(
  page: import("@playwright/test").Page,
  pageName: string,
): Promise<PageIssue[]> {
  const issues: PageIssue[] = [];

  // Find all buttons and clickable elements
  const buttons = await page.locator('button:visible, [role="button"]:visible, a.btn:visible').all();

  for (let i = 0; i < Math.min(buttons.length, 15); i++) {
    const btn = buttons[i];
    try {
      const text = (await btn.textContent())?.trim().slice(0, 50) || `button[${i}]`;
      const isDisabled = await btn.isDisabled().catch(() => false);
      if (isDisabled) continue;

      // Skip dangerous buttons (delete, logout, send, publish, purchase, submit)
      const lowerText = text.toLowerCase();
      if (
        lowerText.includes("delete") ||
        lowerText.includes("logout") ||
        lowerText.includes("log out") ||
        lowerText.includes("sign out") ||
        lowerText.includes("send") ||
        lowerText.includes("publish") ||
        lowerText.includes("purchase") ||
        lowerText.includes("submit") ||
        lowerText.includes("confirm") ||
        lowerText.includes("remove") ||
        lowerText.includes("cancel sub") ||
        lowerText.includes("execute")
      )
        continue;

      // Skip links to external sites
      const href = await btn.getAttribute("href").catch(() => null);
      if (href && (href.startsWith("http") && !href.includes("strategy-investor"))) continue;

      // Click and wait
      await btn.click({ timeout: 5_000 });
      await page.waitForTimeout(1000);

      // Check for errors after click
      const bodyAfter = (await page.textContent("body")) ?? "";
      if (
        bodyAfter.includes("Something Went Wrong") ||
        bodyAfter.includes("Application error")
      ) {
        issues.push({
          type: "interaction_error",
          detail: `Clicking "${text}" on ${pageName} triggered error boundary`,
        });
      }
    } catch (clickErr: unknown) {
      // Click failures are expected for some elements (e.g., already navigated away)
    }
  }

  return issues;
}

/* ── Test Suites ───────────────────────────────────────────────────────── */

// Global findings collector
const ALL_FINDINGS: { page: string; issues: PageIssue[] }[] = [];

test.describe("Production Audit — Public Pages", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  for (const { path: pagePath, name, marker } of PUBLIC_PAGES) {
    test(`[PUBLIC] ${name} (${pagePath})`, async ({ page }) => {
      const url = `${BASE_URL}${pagePath}`;
      const issues = await auditPage(page, url, `public_${name}`, marker);

      // Also audit interactive elements on a few key pages
      if (["/", "/pricing/", "/features/", "/strategies/"].includes(pagePath)) {
        const clickIssues = await auditInteractiveElements(page, name);
        issues.push(...clickIssues);
      }

      if (issues.length > 0) {
        ALL_FINDINGS.push({ page: `[PUBLIC] ${name} ${pagePath}`, issues });
        console.log(`\n⚠️  ${name} (${pagePath}): ${issues.length} issue(s)`);
        for (const issue of issues) {
          console.log(`   ${issue.type}: ${issue.detail}`);
        }
      } else {
        console.log(`✅ ${name} (${pagePath}): OK`);
      }

      // Don't fail the test — we want to collect ALL findings
      // Just report them
    });
  }
});

test.describe("Production Audit — Authenticated Pages", () => {
  // Use project-level storageState (from globalSetup)

  for (const { path: pagePath, name, marker } of AUTHENTICATED_PAGES) {
    test(`[AUTH] ${name} (${pagePath})`, async ({ page }) => {
      const url = `${BASE_URL}${pagePath}`;

      // Check if we got redirected to login (auth not working)
      const issues = await auditPage(page, url, `auth_${name}`, marker);

      // Check for auth redirect
      const currentUrl = page.url();
      if (currentUrl.includes("/login")) {
        issues.push({
          type: "error_boundary",
          detail: `Redirected to login — auth may not be working for ${pagePath}`,
        });
      }

      // Audit interactive elements on key pages
      if (
        [
          "/dashboard/",
          "/analysis/",
          "/portfolios/",
          "/strategies/",
          "/billing/",
          "/watchlist/",
          "/stress-test/",
        ].includes(pagePath)
      ) {
        const clickIssues = await auditInteractiveElements(page, name);
        issues.push(...clickIssues);
      }

      if (issues.length > 0) {
        ALL_FINDINGS.push({ page: `[AUTH] ${name} ${pagePath}`, issues });
        console.log(`\n⚠️  ${name} (${pagePath}): ${issues.length} issue(s)`);
        for (const issue of issues) {
          console.log(`   ${issue.type}: ${issue.detail}`);
        }
      } else {
        console.log(`✅ ${name} (${pagePath}): OK`);
      }
    });
  }
});

/* ── Final summary ─────────────────────────────────────────────────────── */

test.afterAll(() => {
  const summaryPath = path.join(SCREENSHOT_DIR, "AUDIT_REPORT.txt");
  const lines: string[] = [
    "═══════════════════════════════════════════════════════════",
    "  PRODUCTION SITE AUDIT REPORT",
    `  Date: ${new Date().toISOString()}`,
    `  Base URL: ${BASE_URL}`,
    "═══════════════════════════════════════════════════════════",
    "",
  ];

  if (ALL_FINDINGS.length === 0) {
    lines.push("🎉 No issues found across all pages!");
  } else {
    let totalIssues = 0;
    for (const finding of ALL_FINDINGS) {
      totalIssues += finding.issues.length;
      lines.push(`\n📄 ${finding.page}`);
      for (const issue of finding.issues) {
        lines.push(`   [${issue.type}] ${issue.detail}`);
      }
    }
    lines.push("");
    lines.push(`───────────────────────────────────────────────────────`);
    lines.push(
      `Total: ${totalIssues} issue(s) across ${ALL_FINDINGS.length} page(s)`,
    );

    // Summary by type
    const byType: Record<string, number> = {};
    for (const f of ALL_FINDINGS) {
      for (const i of f.issues) {
        byType[i.type] = (byType[i.type] ?? 0) + 1;
      }
    }
    lines.push("\nBreakdown by type:");
    for (const [type, count] of Object.entries(byType).sort((a, b) => b[1] - a[1])) {
      lines.push(`  ${type}: ${count}`);
    }
  }

  const report = lines.join("\n");
  fs.writeFileSync(summaryPath, report);
  console.log("\n" + report);
  console.log(`\n📸 Screenshots saved to: ${SCREENSHOT_DIR}`);
  console.log(`📋 Report saved to: ${summaryPath}`);
});
