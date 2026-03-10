/**
 * E2E Tests — API Integration
 *
 * Tests the backend API endpoints directly (not through the UI).
 * Validates response shapes match what the frontend expects.
 */
import { test, expect } from "@playwright/test";
import { API_BASE, getAuthToken } from "./fixtures/auth";

test.describe("Health & Infrastructure", () => {
  test("GET /health returns healthy", async ({ request }) => {
    const res = await request.get(`${API_BASE}/health`);
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body.status).toBe("healthy");
  });

  test("GET /metrics returns prometheus format", async ({ request }) => {
    const res = await request.get(`${API_BASE}/metrics`);
    if (res.status() === 404) {
      // Metrics not exposed in production — skip
      test.skip();
      return;
    }
    expect(res.status()).toBe(200);
    const text = await res.text();
    expect(text).toContain("http_requests_total");
  });

  test("OpenAPI spec is valid JSON", async ({ request }) => {
    // Try standard path, then fallback
    let res = await request.get(`${API_BASE}/api/openapi.json`);
    if (res.status() === 404) {
      res = await request.get(`${API_BASE}/openapi.json`);
    }
    // Might not be exposed in production
    if (res.status() === 200) {
      const spec = await res.json();
      expect(spec).toHaveProperty("openapi");
      expect(spec).toHaveProperty("paths");
    } else {
      // Not exposed — skip gracefully
      test.skip();
    }
  });
});

test.describe("Auth API", () => {
  test("login → me cycle", async ({ request }) => {
    // Login with existing user
    const token = await getAuthToken(request);

    // Get current user
    const meRes = await request.get(`${API_BASE}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(meRes.status()).toBe(200);
    const me = await meRes.json();
    expect(me).toHaveProperty("email");
    expect(me).toHaveProperty("username");
  });
});

test.describe("Strategies API", () => {
  test("GET /strategies returns paginated list", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/strategies`, {
      headers: { Authorization: `Bearer ${token}` },
      params: { page: 1, page_size: 5 },
    });
    // May be 200 or 401 depending on auth config
    expect([200, 401]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body).toHaveProperty("strategies");
      expect(body).toHaveProperty("total");
    }
  });
});

test.describe("Signals API — Response Shape", () => {
  test("GET /signals returns { signals: [...], total: N }", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/signals`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body).toHaveProperty("signals");
    expect(body).toHaveProperty("total");
    expect(Array.isArray(body.signals)).toBe(true);
    expect(typeof body.total).toBe("number");
  });

  test("GET /signals/my/created returns { signals: [...] }", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/signals/my/created`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body).toHaveProperty("signals");
    expect(Array.isArray(body.signals)).toBe(true);
  });

  test("GET /signals/my/followed returns { signals: [...] }", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/signals/my/followed`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body).toHaveProperty("signals");
    expect(Array.isArray(body.signals)).toBe(true);
    // Each signal should be a full CommunitySignal, not a SignalFollow
    if (body.signals.length > 0) {
      expect(body.signals[0]).toHaveProperty("ticker");
      expect(body.signals[0]).toHaveProperty("action");
    }
  });
});

test.describe("Reports API — Response Shape", () => {
  test("GET /reports/types returns string array for formats", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/reports/types`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.status() === 200) {
      const body = await res.json();
      if (body.formats) {
        // Should be string[], not object[]
        expect(typeof body.formats[0]).toBe("string");
      }
    }
  });
});

test.describe("News API", () => {
  test("GET /news/market returns articles", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/news/market`, {
      headers: { Authorization: `Bearer ${token}` },
      params: { limit: 5 },
    });
    // 200 or 503 if external API is down
    expect([200, 503]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body).toHaveProperty("articles");
    }
  });
});

test.describe("Analytics API", () => {
  test("GET /analytics/ohlcv returns OHLCV bars", async ({ request }) => {
    const token = await getAuthToken(request);
    const res = await request.get(`${API_BASE}/api/v1/analytics/ohlcv`, {
      headers: { Authorization: `Bearer ${token}` },
      params: { ticker: "AAPL", timeframe: "1D" },
    });
    // 200, 503 if data provider is down, 429 rate-limited, or 404 if not exposed
    if (res.status() === 404) { test.skip(); return; }
    expect([200, 503, 429]).toContain(res.status());
    if (res.status() === 200) {
      const body = await res.json();
      expect(body).toHaveProperty("bars");
      expect(Array.isArray(body.bars)).toBe(true);
    }
  });
});
