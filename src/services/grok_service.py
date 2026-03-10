"""
Grok AI Integration Service

Uses xAI's Grok API as an alternative/backup to Claude for AI operations.
Grok API is OpenAI-compatible, making integration straightforward.

Features:
- Analysis and insights generation
- Code review assistance
- Feature recommendations
- Executive summary generation
"""

import json
import logging
import os
from dataclasses import dataclass

import httpx

from src.config.settings import config

logger = logging.getLogger(__name__)


@dataclass
class GrokResponse:
    """Response from Grok API."""

    success: bool
    content: str = ""
    usage: dict = None
    error: str = None


class GrokService:
    """
    Grok AI service using xAI's API.

    Uses OpenAI-compatible API format.
    """

    BASE_URL = "https://api.x.ai/v1"

    def __init__(self, api_key: str = None):
        """Initialize Grok service."""
        self.api_key = api_key or config.GROK_API_KEY
        self.model = config.GROK_MODEL or "grok-2-latest"
        self.timeout = float(os.environ.get("GROK_TIMEOUT", "60"))
        self.enabled = bool(self.api_key)

        if self.enabled:
            logger.info(f"Grok service initialized with model: {self.model}")
        else:
            logger.warning("Grok API key not configured")

    def _make_request(
        self, messages: list[dict], max_tokens: int = 2000, temperature: float = 0.7
    ) -> GrokResponse:
        """Make request to Grok API."""
        if not self.enabled:
            return GrokResponse(success=False, error="Grok not configured")

        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }

            payload = {
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }

            # NOTE: Intentionally uses sync httpx.Client (not the shared async pool
            # from src.core.http_client) because _make_request is synchronous.
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(
                    f"{self.BASE_URL}/chat/completions", headers=headers, json=payload
                )
                response.raise_for_status()

                data = response.json()
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})

                return GrokResponse(success=True, content=content, usage=usage)

        except httpx.HTTPStatusError as e:
            logger.error(f"Grok API HTTP error: {e}")
            return GrokResponse(
                success=False, error=f"HTTP {e.response.status_code}: {e.response.text}"
            )
        except Exception as e:
            logger.error(f"Grok API error: {e}")
            return GrokResponse(success=False, error=str(e))

    def analyze_system_health(self, context: dict) -> GrokResponse:
        """Generate system health analysis."""
        prompt = f"""Analyze the following system health data for a robo-advisor investment application and provide insights:

{json.dumps(context, indent=2, default=str)}

Provide:
1. Executive summary (2-3 sentences)
2. Critical issues that need immediate attention
3. Recommendations for improvement
4. Overall health assessment (healthy/needs attention/critical)

Format as JSON with keys: summary, critical_issues, recommendations, assessment"""

        messages = [
            {
                "role": "system",
                "content": "You are an expert DevOps and system reliability engineer analyzing a financial application.",
            },
            {"role": "user", "content": prompt},
        ]

        return self._make_request(messages, max_tokens=1500)

    def review_code(self, code: str, file_path: str) -> GrokResponse:
        """Review code for quality issues."""
        prompt = f"""Review the following Python code from a robo-advisor investment application for quality issues:

File: {file_path}

```python
{code[:5000]}  # Truncate if too long
```

Identify:
1. Security vulnerabilities
2. Code smells and anti-patterns
3. Performance issues
4. Best practice violations
5. Suggested improvements

Format as JSON array with objects containing: issue_type, severity (critical/high/medium/low), line_number (if applicable), description, suggested_fix"""

        messages = [
            {
                "role": "system",
                "content": "You are an expert Python code reviewer specializing in financial applications and security.",
            },
            {"role": "user", "content": prompt},
        ]

        return self._make_request(messages, max_tokens=2000, temperature=0.3)

    def generate_feature_recommendations(self, app_context: dict) -> GrokResponse:
        """Generate feature recommendations for the app."""
        prompt = f"""Based on the following context about a robo-advisor investment application, suggest 3 new features that would improve user experience and business value:

App Context:
{json.dumps(app_context, indent=2)}

For each feature provide:
1. title: Short descriptive title
2. description: Detailed description
3. business_case: Why this feature would be valuable
4. category: One of [trading, analysis, reporting, notification, ui, admin]
5. priority_score: 1-10 (10 being highest)
6. estimated_effort_days: Development estimate
7. user_story: "As a [user type], I want to [action] so that [benefit]"

Respond with a JSON array of feature objects."""

        messages = [
            {
                "role": "system",
                "content": "You are a product manager for a fintech application with expertise in user experience and investment platforms.",
            },
            {"role": "user", "content": prompt},
        ]

        return self._make_request(messages, max_tokens=2000)

    def generate_weekly_summary(
        self, incidents: list[dict], metrics: dict, features_added: list[str], code_issues: int
    ) -> GrokResponse:
        """Generate weekly operations summary for email."""
        prompt = f"""Generate a professional weekly operations summary email for a robo-advisor platform admin team.

Data for this week:
- Incidents: {json.dumps(incidents, indent=2, default=str)}
- Performance Metrics: {json.dumps(metrics, indent=2, default=str)}
- Features Added/Updated: {features_added}
- Code Issues Found: {code_issues}

Create an email with:
1. Executive Summary (2-3 sentences highlighting key points)
2. Health Status (overall system health)
3. Incidents Summary (if any)
4. Performance Highlights
5. Recommendations for Next Week
6. Action Items (if any)

Format as HTML email body (no subject line, just body content)."""

        messages = [
            {
                "role": "system",
                "content": "You are a technical writer creating professional DevOps reports for financial technology companies.",
            },
            {"role": "user", "content": prompt},
        ]

        return self._make_request(messages, max_tokens=2000)

    def explain_incident(self, incident: dict) -> GrokResponse:
        """Generate human-readable explanation of an incident."""
        prompt = f"""Explain the following system incident in clear, non-technical terms for stakeholders:

Incident Details:
{json.dumps(incident, indent=2, default=str)}

Provide:
1. What happened (simple explanation)
2. Impact on users
3. Root cause (if determinable)
4. Resolution steps taken/recommended
5. Prevention measures

Keep the explanation concise but informative."""

        messages = [
            {
                "role": "system",
                "content": "You are a technical support specialist explaining system issues to non-technical stakeholders.",
            },
            {"role": "user", "content": prompt},
        ]

        return self._make_request(messages, max_tokens=1000)


# Singleton instance
_grok_service: GrokService | None = None


def get_grok_service() -> GrokService:
    """Get the global Grok service instance."""
    global _grok_service
    if _grok_service is None:
        _grok_service = GrokService()
    return _grok_service
