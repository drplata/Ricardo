"""
Load Testing with Locust

Simulates realistic user traffic patterns against the Strategy Investor API.
Covers the most critical and frequently-hit endpoints.

Usage:
    locust -f tests/load/locustfile.py --host=http://localhost:8000
    locust -f tests/load/locustfile.py --host=https://api.strategyinvestor.com

Web UI:  http://localhost:8089
Headless: locust -f tests/load/locustfile.py --headless -u 50 -r 5 --run-time 2m
"""

from __future__ import annotations

import os
import random

from locust import HttpUser, between, events, task


class HealthCheckUser(HttpUser):
    """
    Lightweight user that only hits health/status endpoints.
    Simulates monitoring probes and uptime checks.
    """

    weight = 1  # Low proportion of total traffic
    wait_time = between(5, 15)

    @task
    def health(self):
        with self.client.get("/api/v1/health", catch_response=True) as resp:
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") != "healthy":
                    resp.failure(f"Unhealthy: {data}")
            else:
                resp.failure(f"Status {resp.status_code}")

    @task
    def metrics(self):
        self.client.get("/api/v1/health/metrics")


class AnonymousUser(HttpUser):
    """
    Unauthenticated user browsing public endpoints.
    Simulates visitors exploring the platform before signing up.
    """

    weight = 3
    wait_time = between(2, 8)

    @task(5)
    def list_strategies(self):
        self.client.get("/api/v1/strategies")

    @task(2)
    def view_strategy(self):
        strategy_ids = [1, 2, 3, 4, 5]
        sid = random.choice(strategy_ids)
        self.client.get(f"/api/v1/strategies/{sid}")

    @task(1)
    def attempt_login(self):
        """Simulate failed login to test rate limiting."""
        self.client.post(
            "/api/v1/auth/login",
            json={
                "email": f"loadtest-{random.randint(1, 100)}@example.com",
                "password": "wrongpassword",
            },
            catch_response=True,
        )


class AuthenticatedUser(HttpUser):
    """
    Logged-in user performing typical dashboard operations.
    Uses a test account (set via environment variable).
    """

    weight = 6  # Majority of realistic traffic
    wait_time = between(1, 5)

    def on_start(self):
        """Login and store JWT token."""
        email = os.environ.get("LOAD_TEST_EMAIL", "loadtest@example.com")
        password = os.environ.get("LOAD_TEST_PASSWORD", "LoadTest123!@#")

        resp = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        if resp.status_code == 200:
            token = resp.json().get("access_token", "")
            self.client.headers.update({"Authorization": f"Bearer {token}"})
            self._authenticated = True
        else:
            self._authenticated = False

    @task(10)
    def dashboard(self):
        if not getattr(self, "_authenticated", False):
            return
        self.client.get("/api/v1/users/me")

    @task(5)
    def portfolio(self):
        if not getattr(self, "_authenticated", False):
            return
        self.client.get("/api/v1/portfolio")

    @task(3)
    def list_orders(self):
        if not getattr(self, "_authenticated", False):
            return
        self.client.get("/api/v1/trading/orders")

    @task(2)
    def market_data(self):
        tickers = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA"]
        ticker = random.choice(tickers)
        self.client.get(f"/api/v1/market/{ticker}/quote")

    @task(1)
    def recommendations(self):
        if not getattr(self, "_authenticated", False):
            return
        self.client.get("/api/v1/recommendations")


# ===========================================================================
# EVENT HOOKS — print summary statistics
# ===========================================================================


@events.quitting.add_listener
def on_quitting(environment, **_kwargs):
    """Print failure summary on exit."""
    stats = environment.runner.stats
    if stats.total.fail_ratio > 0.05:
        print(f"\n⚠️  FAIL RATIO: {stats.total.fail_ratio:.1%} — exceeds 5% threshold")
    if stats.total.avg_response_time > 500:
        print(f"\n⚠️  AVG RESPONSE: {stats.total.avg_response_time:.0f}ms — exceeds 500ms target")
